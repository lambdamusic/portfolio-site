"""
What the Resources page lists besides the database (#22). Guides are the
interactive one-pagers in static/pages/.

Talk slides live in the database: a Publication's `slides_url` (a PDF on the
support site, usually public_slides/) puts it on the Resources page, on Events
and on its own talk or paper page. EXTRA_DECKS is only for the few decks that
have no talk or paper record. A deck's thumbnail is
static/resources/decks/<PDF file name without .pdf>.jpg, see deck_thumb().

The decks that were on SlideShare were downloaded from there on 2026-11-24;
the account's inventory CSV is in the researcher backlog,
plans/022-resources-page/slideshare/.
"""

import os
from urllib.parse import urlparse

SLIDES = "https://lambdamusic.github.io/support.michelepasin.org/public_slides/"

GUIDES = [
	{
		"title": "Quiver, don't Quake: a field guide",
		"url": "/media/static/pages/quiver-dont-quake-field-guide.html",
		"img": "blog_img/2026-11-13-quiver-dont-quake-field-guide.jpg",
		"post": "/blog/2026/11/13/quiver-dont-quake/",
		"meta": "2026 · themes, critics and quotes from Nadim Sadek's book",
	},
	{
		"title": "The Mom Test: a field guide",
		"url": "/media/static/pages/mom-test-field-guide.html",
		"img": "blog_img/2026-10-11-mom-test-field-guide.jpg",
		"post": "/blog/2026/10/11/the-mom-test/",
		"meta": "2026 · how to ask customers questions they can't lie about",
	},
	{
		"title": "Deep Work: a field guide",
		"url": "/media/static/pages/deep-work-field-guide.html",
		"img": "blog_img/2023-07-01-deep-work-field-guide.jpg",
		"post": "/blog/2023/07/01/deep-work/",
		"meta": "2023 · Cal Newport's rules for focused work",
	},
]


# Notebooks (#37), newest first. All are copies in notebooks/ in this repo, so
# their links don't depend on repos I don't control. A tile links to GitHub's
# view of the copy (it shows the outputs) and to Colab opening the same copy.
# The thumbnail is static/resources/notebooks/<file without .ipynb>.jpg.
#
# The ones in notebooks/dimensions-api-lab/ are saved copies from the Dimensions
# API Lab (MIT, Digital Science; see the README there): their tile also links to
# the live page on api-lab.dimensions.ai, which Digital Science maintains.
# tools/check-links skips external links, so check those now and then.
REPO_NOTEBOOKS = "lambdamusic/portfolio-site/blob/master/notebooks/"
API_LAB = "https://api-lab.dimensions.ai/cookbooks/"


def _notebook(file, title, meta, post="", api_lab=""):
	name = os.path.splitext(file)[0]
	return {
		"title": title, "meta": meta, "post": post,
		"github": "https://github.com/" + REPO_NOTEBOOKS + file,
		"colab": "https://colab.research.google.com/github/" + REPO_NOTEBOOKS + file,
		"img": "resources/notebooks/" + name + ".jpg",
		"api_lab": API_LAB + api_lab + ".html" if api_lab else "",
	}


NOTEBOOKS = [
	_notebook("2026-04-latin-america-funding-dimensions-api.ipynb",
		"Analysing research funding in Latin America",
		"2026 · a tutorial on the Dimensions Analytics API",
		post="/blog/2026/04/21/funding-flows-global-south-clacso/"),
	_notebook("2026-04-latin-america-funding-dimensions-bigquery.ipynb",
		"Latin America research funding patterns",
		"2026 · a tutorial on Dimensions on Google BigQuery",
		post="/blog/2026/04/21/funding-flows-global-south-clacso/"),
	_notebook("2024-09-openalex-topics-explore.ipynb",
		"Topics and other classifications in OpenAlex",
		"2024 · the OpenAlex topics as a tree, for FoamTree",
		post="/blog/2024/09/27/open-alex-topics/"),
	_notebook("2022-06-17-conference-assistant-queries-SHARED.ipynb",
		"Conference assistant queries",
		"2022 · finding out about the speakers at a conference, with the Dimensions API",
		post="/blog/2022/06/30/a-semi-automated-conference-assistant/"),
	_notebook("dimensions-api-lab/report-content-volumes-per-year.ipynb",
		"Report content volumes per year",
		"2020 · how much of each Dimensions content type matches a query, year by year",
		api_lab="10-misc/1-report-content-volumes-per-year"),
	_notebook("dimensions-api-lab/concepts-network-graph.ipynb",
		"Building a concepts co-occurrence network",
		"2020 · a network of the concepts extracted from a set of publications",
		post="/blog/2020/08/06/more-jupyter-notebooks-pyvis-and-networkx/",
		api_lab="2-publications/Concepts-network-graph"),
	_notebook("dimensions-api-lab/organizations-collaboration-network.ipynb",
		"Building an organisations collaboration network diagram",
		"2020 · who an institution publishes with, as a network",
		post="/blog/2020/08/06/more-jupyter-notebooks-pyvis-and-networkx/",
		api_lab="8-organizations/3-Organizations-Collaboration-Network"),
	_notebook("dimensions-api-lab/industry-collaboration.ipynb",
		"Identifying the industry collaborators of an academic institution",
		"2020 · industry partners by country, from co-authored publications",
		post="/blog/2020/01/08/calculating-industry-collaborations-via-grid/",
		api_lab="8-organizations/2-Industry-Collaboration"),
	_notebook("dimensions-api-lab/simple-topic-analysis.ipynb",
		"Simple topic analysis",
		"2019 · the concepts in a set of publications, from counts to a word cloud",
		api_lab="2-publications/Simple-topic-analysis"),
	_notebook("dimensions-api-lab/patents-referencing-a-research-organization.ipynb",
		"Patents referencing a research organisation",
		"2019 · the patents citing an institution's publications",
		api_lab="5-patents/1-Patents-referencing-a-Research-Organization"),
]


def deck_thumb(pdf_url):
	"""The thumbnail's name: the PDF's file name without .pdf."""
	return os.path.splitext(os.path.basename(urlparse(pdf_url).path))[0]


def _deck(date, title, event, name, post="", slideshare=""):
	pdf = SLIDES + name + ".pdf"
	return {
		"date": date, "year": date[:4], "title": title, "event": event,
		"pdf": pdf, "thumb": deck_thumb(pdf), "pub_url": "", "pub_label": "",
		"post": post, "slideshare": slideshare,
	}


# Decks with no talk or paper record, newest first.
EXTRA_DECKS = [
	_deck("2023-07", "Designing great dashboards: tips from data visualization and information architecture",
		"A slide deck for dashboard developers", "2023-07-designing-great-dashboards",
		post="/blog/2023/07/06/designing-great-dashboards/",
		slideshare="https://www.slideshare.net/slideshow/designing-great-dashboards-a-slidedeck-for-dashboard-developers/259009125"),
]
