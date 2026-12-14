#!/usr/bin/env python
# encoding: utf-8

from django.shortcuts import render, redirect, get_object_or_404
from django.utils.http import urlquote
from django.http import HttpResponse, HttpResponseNotFound
from django.db.models import Q, Count, Case, When, Value, IntegerField
from django.db.models.functions import ExtractYear

import datetime
from collections import Counter
import json
import re
import os
from time import strftime
import markdown
# import time
# import random

from render_block import render_block_to_string

from settings import STATICFILES_DIRS, BLOGS_ROOT, FLICKR_API_KEY, FLICKR_API_SECRET
from myutils.myutils import add_lazy_loading_to_images

from researchapp.models import *
from researchapp.topics import *
from researchapp.pub_locations import coords_for

from researchapp.management.commands.do_blogs_reindex import parse_markdown
from . import seo
from .resources_data import GUIDES, EXTRA_DECKS, NOTEBOOKS, deck_thumb
from .views_seo import section_redirect

APP = "portfolioapp"


# ===========
# views with single landing page
# ===========


# the blog's five topic categories, in the order the Words filter shows them
PROJECT_TOPICS = ["knowledge-engineering", "research-analytics", "data-science", "digital-humanities", "computermusic"]


def by_last_active(projects):
	"""
	Projects grouped by the year they ended, most recent first, with active ones
	(`isactive`, or no end date) counting as ending this year; within a year,
	newest start first (#34). So a project that ran in 2026 comes before one
	running since 2022, and long-running active work (Ontospy, since 2014) sits
	above everything that ended before this year: by start date alone it came
	25th of 41.
	"""
	this_year = datetime.date.today().year
	end_year = Case(When(Q(isactive=True) | Q(dateto__isnull=True), then=Value(this_year)),
		default=ExtractYear("dateto"), output_field=IntegerField())
	return projects.annotate(_end_year=end_year).order_by("-_end_year", "-datefrom")


def project_filters(projects):
	"""
	The Topic and Type rows above the projects grid (#18): each value with the
	number of projects carrying it. The filtering itself happens in the browser
	(static/js/projects-filter.js), so wget mirrors a single page, not one per
	combination of topic and type.
	"""
	topics = Counter(c.name for p in projects for c in p.categories.all())
	types = Counter(p.ptype for p in projects)
	return {
		'project_topics': [(slug, topics[slug]) for slug in PROJECT_TOPICS if topics[slug]],
		'project_types': sorted([(key, label, types[key]) for key, label in Project.PTYPES if types[key]],
			key=lambda t: t[1]),  # alphabetical by label
	}


def home(request):
	"""
	the homepage is the projects grid, served at / (not redirected) so the
	homepage keeps its own URL; its canonical is / too (see pages/projects.html)
	"""
	return projects(request)


def frontpage(request):
	"""
	A front page: recent writing, talks and sounds above a short selection of
	projects. Tried as the homepage and not kept (2026-11-08): the project grid
	stays the landing page. Served at /frontpage/, which nothing links to and
	site-dump doesn't list, so the static site never publishes it; its
	canonical points at / in case it ever escapes.
	"""
	talks = PubType.objects.get(pk=12)
	pubs = Publication.objects.exclude(review=True)
	# the pieces: blog posts with a `video:` line, as on the Sounds page
	sounds = pubs.filter(pubtype__pk=13).exclude(video="").order_by("-pubdate")
	projects = by_last_active(Project.objects.exclude(review=True))
	context = {
		'latest_words': pubs.exclude(pubtype=talks).order_by('-pubdate')[:6],
		'latest_talks': pubs.filter(isspeaking=True).order_by('-pubdate')[:4],
		'latest_sounds': sounds[:4],
		'projects': projects[:8],
		'project_count': projects.count(),
		'canonical_path': '/',
	}
	context.update(seo.seo_context(nodes=[seo.website(), seo.person(full=True)], og_title="Michele Pasin"))
	return render(request, APP + '/pages/frontpage.html', context)



def about(request):
	"""
	bio page
	"""
	context = seo.seo_context(nodes=[seo.profile_page(), seo.person(full=True)], og_title="About | Michele Pasin")
	return render(request, APP + '/pages/about-bio.html', context)



def contact(request):
	"""
	the contact form now sits at the end of the About page (2026-11-08); the old
	URL stays as a redirect page (listed in tools/site-dump, nothing links here)
	"""
	return section_redirect(request, target="/about/#contact")



def photos(request):
	"""
	photos page
	"""

	import flickrapi
	api_key = FLICKR_API_KEY
	secret = FLICKR_API_SECRET
	flickr = flickrapi.FlickrAPI(api_key, secret, cache=True)
	sets = flickr.photosets_getList(user_id='76186999@N00')
	sets_list = []

	for s in sets.find('photosets').findall('photoset'):
		# tip: inspect the s object to see what methods are available
		url = "https://www.flickr.com/photos/mikele/sets/%s/" % s.get(
			'id')
		d = (s[0].text, url, s.get('photos'))  # title, id and count
		sets_list += [d]
	context = {
		'sets_list' : sets_list
	}

	return render(request, APP + '/pages/photos.html', context)



def events(request):
	"""
	events page

	Alongside the list, emit the data for the world map: one entry per talk
	that has a known location, keyed by the same index the template puts on
	each list row so hovering either side can highlight the other.

	Unmapped places (a `pubplace` string with no entry in PUB_LOCATIONS)
	are simply skipped - the talk still lists, it just gets no dot. See
	researchapp/pub_locations.py, and `tools/geocode-pub-places`.

	A talk with a deck (`slides_url`) gets a link to its slides.
	"""

	return_items = Publication.objects.filter(
		isspeaking=True).order_by('-pubdate')


	map_points = []
	for i, pub in enumerate(return_items):
		latlon = coords_for(pub.pubplace)
		if not latlon:
			continue
		map_points.append({
			'i': i,
			'lat': latlon[0],
			'lon': latlon[1],
			'place': pub.pubplace.strip(),
			'year': pub.pubdate.year,
			'title': pub.title,
			'url': pub.get_absolute_url(),
		})

	context = {
		'return_items': return_items,
		'map_points_json': json.dumps(map_points),
		'mapped_count': len(map_points),
		'mapped_places': len({(p['lat'], p['lon']) for p in map_points}),
	}

	return render(request, APP + '/pages/events.html', context)



# ===========
# views with details pages 
# ===========


def projects(request, namedetail=""):
	"""
	projects page
	"""
	context = {}

	if not namedetail:

		# PROJECTS LIST PAGE

		_format = request.GET.get('format', 'html')

		if _format == 'txt':
			projects = Project.objects.all()
			templatee = 'projects.txt'
		else:
			projects = by_last_active(Project.objects.all()).prefetch_related('categories')
			templatee = 'projects.html'

		context = {
			'projects': projects,
			'canonical_path': '/',  # / and /projects/ are the same page
		}
		if _format != 'txt':
			context.update(project_filters(projects))
		# the grid is the homepage (canonical /): declare the site and its author
		context.update(seo.seo_context(nodes=[seo.website(), seo.person(full=True)], og_title="Michele Pasin"))


	else:

		# PROJECTS DETAIL PAGE 

		return_item = get_object_or_404(Project, urlstub=namedetail)

		projects = list(Project.objects.all())
		this_index = projects.index(return_item)

		# next = projects[this_index + 1] if len(projects) > (
		# 	this_index + 1) else projects[0]  # recursive
		# prev = projects[this_index - 1] if (this_index - 1) >= 0 else None

		# load images from manually managed folder

		project_images_names = []
		THUMBS_FILES = ["thumb.png", "thumb.jpg"]  # the grid thumbnail, not part of the gallery

		project_images_dir = STATICFILES_DIRS[
			0] + "/manual_img/" + return_item.urlstub
		if os.path.exists(project_images_dir):
			for f in os.listdir(project_images_dir):
				if os.path.isfile(os.path.join(project_images_dir, f)):
					if not f.startswith((".", "~")) and f not in THUMBS_FILES:
						project_images_names += [f]

		if request.user.is_superuser:
			admin_change_url = return_item.get_admin_url()
		else:
			admin_change_url = None


		html_description = markdown.markdown(return_item.description, extensions=['fenced_code', 'codehilite'])
		html_description = add_lazy_loading_to_images(html_description)

		context = {
			'admin_change_url': admin_change_url,
			'return_item': return_item,
			'return_item_desc': html_description,
			'project_images_names': sorted(project_images_names),
		}
		context.update(project_page_context(return_item))
		context.update(seo.seo_context(
			nodes=[seo.project(return_item), seo.person(),
				seo.breadcrumbs(("Home", "/"), (return_item.title, None))],
			og_title=return_item.title, og_image=seo.project_image(return_item)))

		templatee = "detail-projects.html"


	return render(request, APP + '/pages/' + templatee, context)





def project_page_context(return_item):
	"""
	The project page's extras: links labelled by their site when they have no
	name, the writing linked to the project (posts via their `project:` front
	matter, papers via the admin), and four neighbours by shared tags.
	"""
	from urllib.parse import urlparse

	links = []
	for url, name in return_item.all_urls():
		host = urlparse(url).netloc
		if not name or name.startswith("http"):  # some names are just the URL again
			name = host[4:] if host.startswith("www.") else host
		links.append((url, name))

	writing = Publication.objects.filter(project=return_item).exclude(review=True).order_by('-pubdate')

	# neighbours: most topics in common, then the same type, then most recent
	others = Project.objects.exclude(pk=return_item.pk)
	same_type = Case(When(ptype=return_item.ptype, then=Value(0)), default=Value(1), output_field=IntegerField())
	related = list(others.filter(categories__in=return_item.categories.all())
		.annotate(shared=Count('categories'), _type=same_type).order_by('-shared', '_type', '-datefrom')[:4])
	if len(related) < 4:
		taken = [p.pk for p in related]
		related += list(others.exclude(pk__in=taken).order_by('-datefrom')[:4 - len(related)])

	return {
		'project_links': links,
		'project_writing': writing,
		'related_projects': related,
		'project_count': Project.objects.count(),
	}


def youtube_id(html):
	"""the first YouTube video id in an embed code, or an empty string"""
	found = re.search(r'youtube(?:-nocookie)?\.com/embed/([\w-]{11})', html or "")
	return found.group(1) if found else ""


def sounds(request, namedetail=""):
	"""
	The Sounds page: the pieces (blog posts with a `video:` line) as video
	thumbnails, the two albums as covers, singles as a list. The albums keep
	their own ?k= pages. Old item pages for livecoding pieces redirect to the
	post with the same video.
	"""

	_subpage = request.GET.get('k', '')
	context = {}
	if not namedetail:

		if _subpage == "kryos":
			items = Item.objects.filter(pk=7)
			templatee = "sounds-kryos.html"

		elif _subpage == "rebirth":
			items = Item.objects.filter(pk=34)
			templatee = "sounds-rebirth.html"

		else:
			# the landing page; the old ?k=livecoding and ?k=singles tabs are part of it now
			return sounds_page(request)

		context = {
			'sounds_subpage' : _subpage,
			'items' : items,
			# a real page behind ?k=, which the static site only has as wget's
			# index.html%3Fk=… file: make that file the canonical
			'canonical_path': f"/sounds/index.html%3Fk={_subpage}.html",
		}

	else:

		# the sounds pages link with urlstub|lower, e.g. ATMevent -> atmevent
		return_item = get_object_or_404(Item, urlstub__iexact=namedetail)

		# livecoding pieces moved to blog posts (2026-11-08): point the old
		# page at the post that has the same video (listed in tools/site-dump)
		video = youtube_id(return_item.embedcode1)
		post = video and Publication.objects.filter(pubtype__pk=13, video=video).first()
		if post:
			return section_redirect(request, target=post.get_absolute_url())

		if request.user.is_superuser:
			admin_change_url = return_item.get_admin_url()
		else:
			admin_change_url = None

		context = {
			'return_item': return_item,  # 2021-08-31 pass full object
			'itemtitle': return_item.title,
			'admin_change_url' : admin_change_url,
			'itemdesc': return_item.description,
			'itemembed1': return_item.embedcode1,
			'itemembed2': return_item.embedcode2,
			'datefrom': return_item.date,
			'all_urls': return_item.all_urls(),
			# the sounds pages link here without the trailing slash, so wget
			# saves sounds/<stub>.html and the static site serves /sounds/<stub>
			'canonical_path': f"/sounds/{return_item.urlstub.lower()}",
		}
		templatee = "detail-sounds.html"

	return render(request, APP + '/pages/' + templatee, context)


def sounds_page(request):
	"""
	The Sounds landing page (pages/sounds.html): pieces, albums, singles. No
	players here: each piece's post has its own, which keeps this page light.
	"""
	pieces = list(Publication.objects.filter(pubtype__pk=13).exclude(review=True)
		.exclude(video="").order_by('-pubdate'))

	# Living pictures (2026-12-08): the @LivingPictures-tv videos, one Item each
	# (type "Living picture"). A tile links to the post with the same video if
	# there is one, else to the item's own page; that post leaves Livecoding.
	living = list(Item.objects.filter(atype__name="Living picture").exclude(review=True)
		.order_by('-date'))
	posts_by_video = {p.video: p for p in pieces}
	for item in living:
		item.video = youtube_id(item.embedcode1)
		post = posts_by_video.get(item.video)
		# relative, no trailing slash, like the singles: wget saves sounds/<stub>.html
		item.link = post.get_absolute_url() if post else item.urlstub.lower()
	living_videos = {item.video for item in living}
	pieces = [p for p in pieces if p.video not in living_videos]

	# Slow walks (2026-12-14, #38): real footage of a place with an original
	# score, on @senza-meta. One Item each (type "Slow walk"), tile -> item page.
	walks = list(Item.objects.filter(atype__name="Slow walk").exclude(review=True)
		.order_by('-date'))
	for item in walks:
		item.video = youtube_id(item.embedcode1)
		item.link = item.urlstub.lower()

	for pub in pieces:
		# "Livecoding: Xanadu" -> "Xanadu": the section heading already says it
		pub.display_title = re.sub(r"^(Livecoding|Event):\s*", "", pub.title)

	# Kryos and Rebirth Fever only have their ?k= pages; Rebirth has no cover
	albums = [
		(Item.objects.get(pk=7), "?k=kryos", "blog_img/Kryos-Noise-Cover.jpg"),
		(Item.objects.get(pk=34), "?k=rebirth", ""),
	]
	singles = list(Item.objects.exclude(review=True).exclude(id__in=[7, 34]).filter(
		atype__name__iexact="music").order_by('-date'))
	# a single whose track is in a living picture links to it: matched on
	# the Bandcamp link the two items share
	video_by_track = {u: item.link for item in living
		for u, _ in item.all_urls() if "bandcamp.com/track/" in u}
	for single in singles:
		single.video_link = next((video_by_track[u] for u, _ in single.all_urls()
			if u in video_by_track), None)

	context = {
		'living': living,
		'walks': walks,
		'pieces': pieces,
		'albums': albums,
		'singles': singles,
	}
	return render(request, APP + '/pages/sounds.html', context)



def resources(request):
	"""
	The Resources page (pages/resources.html, #22): things a reader can use
	rather than read. Interactive guides as tiles, then notebooks (#37), then
	talk slides as PDFs.

	The decks are the publications with a `slides_url`, plus the few with no
	record (resources_data.EXTRA_DECKS). A deck given at more than one event
	(the same `slides_url`) is one tile, under its latest talk, with the others
	named in the event line. Its blog post and SlideShare copy are read from
	the record's links (url1-3).
	"""
	decks, by_pdf = [], {}
	pubs = (Publication.objects.exclude(slides_url="").exclude(slides_url__isnull=True)
		.exclude(review=True).order_by("-pubdate"))
	for p in pubs:
		place = ", ".join(x.strip(" ,") for x in (p.conference, p.pubplace) if x and x.strip(" ,"))
		if p.slides_url in by_pdf:
			by_pdf[p.slides_url]["event"] += "; also %s, %s" % (place, p.pubdate.strftime("%B %Y"))
			continue
		links = [url for url, _ in p.all_urls()]
		deck = {
			"date": p.pubdate.strftime("%Y-%m"), "year": p.pubdate.year,
			"title": p.title, "event": place,
			"pdf": p.slides_url, "thumb": deck_thumb(p.slides_url),
			"pub_url": p.get_absolute_url(),
			"pub_label": "talk page" if p.pubtype_id in (8, 12) else "paper",
			"post": next((u for u in links if "/blog/" in u), ""),
			"slideshare": next((u for u in links if "slideshare.net" in u), ""),
		}
		by_pdf[p.slides_url] = deck
		decks.append(deck)
	decks = sorted(decks + EXTRA_DECKS, key=lambda d: d["date"], reverse=True)
	context = {
		'guides': GUIDES,
		'notebooks': NOTEBOOKS,
		'decks': decks,
	}
	return render(request, APP + '/pages/resources.html', context)


# # ===========
# # SUPPORT FUNCTIONS
# # ===========


# def get_pubs(query, ttype):
# 	""" retrieves pubs info 
	
# 	query: the ordering parameter eg date or pubtype
# 	ttype: the (simplified) type filter  // September 3, 2021

# 	"""

# 	talks = PubType.objects.get(
# 		pk=12)  # used to exclude 'INVITED TALKS' from articles list

# 	QSET = Publication.objects.exclude(review=True)

# 	if query == 'type':
# 		# exclude talks and blog
# 		pubtypegroups_list = PubType.objects.exclude(pk=12).exclude(pk=13).values_list(
# 			'groupfk__name').order_by('groupfk__order').distinct()
# 		# eg [(u'Books',), (u'Journal Articles & Book Chapters',), (u'Articles in Peer-Reviewed Conference or Proceedings',), (u'White papers, Reports, etc.',)]
# 		# NOTE talks are excluded as they don't have any groupfk (meta pubtype)
# 		return_items = []
# 		for x in pubtypegroups_list:
# 			return_items.append(
# 				(x[0], QSET.exclude(pubtype=talks).filter(
# 					pubtype__groupfk__name=x[0])))
# 		return return_items


# 	elif query == 'project':
# 		valid_projects = list(
# 			set([
# 				x[0] for x in QSET.exclude(
# 					pubtype=talks).values_list('project__title') if x[0]
# 			]))
# 		return_items = []
# 		for x in valid_projects:
# 			return_items.append((x, QSET.exclude(
# 				pubtype=talks).filter(project__title=x)))
# 		return_items.sort()  # sort by alpha
# 		return_items.append(('Miscellaneous',
# 							 QSET.filter(project=None)))
# 		return return_items


# 	else:
# 		#  query == 'date':  ==>  always fallback here

# 		# http://127.0.0.1:8000/admin/researchapp/pubtypegroup/

# 		if ttype == "blogs":

# 			ddset = QSET.filter(pubtype__groupfk__pk=6)

# 		elif ttype == "papers":

# 			ddset = QSET.exclude(pubtype=talks).exclude(pubtype__groupfk__pk=6).exclude(pubtype__groupfk__pk=3)

# 		elif ttype == "misc":

# 			ddset = QSET.filter(pubtype__groupfk__pk=3)

# 		else:

# 			ddset = QSET.exclude(pubtype=talks)

# 		valid_years = list(
# 			set([
# 				x[0].year for x in ddset.values_list('pubdate').distinct()
# 			]))
# 		return_items = []
# 		valid_years.sort(reverse=True)
# 		# print valid_years
# 		for x in valid_years:
# 			return_items.append((x, ddset.filter(pubdate__year=x)))
# 		return return_items





# def get_related_pubs(a_pub):
# 	""" retrieves pubs info - with similar title"""

# 	talks = PubType.objects.get(
# 		pk=12)  # used to exclude 'INVITED TALKS' from articles list

# 	words = a_pub.title.split()
# 	words = [x for x in words if len(x) > 3]

# 	q = Q()
# 	for word in words:
# 		q |= Q(title__icontains = word)
# 	pubs = Publication.objects.exclude(
# 				pubtype=talks).exclude(
# 				review=True).filter(q)

# 	valid_years = list(
# 		set([
# 			x[0].year for x in pubs.values_list('pubdate').distinct()
# 		]))
# 	return_items = []
# 	valid_years.sort(reverse=True)
# 	# print valid_years
# 	for x in valid_years:
# 		return_items.append((x, pubs.filter(pubdate__year=x)))
# 	return return_items





