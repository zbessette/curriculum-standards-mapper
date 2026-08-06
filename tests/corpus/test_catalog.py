from app.corpus.catalog import CVTE_URL_TEMPLATE, FrameworkSource, find_source, list_sources


def test_catalog_covers_the_ma_cvte_programs_plus_dlcs():
    sources = list_sources()
    assert len(sources) >= 46
    slugs = {s.slug for s in sources}
    assert "infosupport-services-networking" in slugs
    assert "plumbing" in slugs
    assert "dlcs" in slugs


def test_every_source_is_usable():
    for s in list_sources():
        assert s.slug and s.name and s.url, s.slug
        assert s.kind in ("cvte_docx", "academic_pdf"), s.kind
        assert s.url.startswith("https://"), s.url
        assert s.category in ("Career & Technical", "Academic"), s.category


def test_cvte_urls_follow_the_published_pattern():
    s = find_source("plumbing")
    assert s.url == CVTE_URL_TEMPLATE.format(slug="plumbing")
    assert s.url.endswith("plumbing-standards-skills.docx")


def test_find_source_is_none_for_unknown():
    assert find_source("not-a-real-program") is None


def test_names_are_human_readable():
    s = find_source("infosupport-services-networking")
    assert "Information Support" in s.name
    assert find_source("dlcs").category == "Academic"
