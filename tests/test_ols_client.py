"""Tests for tools.ols_client payload normalisation."""

from __future__ import annotations

from tools.ols_client import OLSClient, _collect_synonyms, _labels_match


class TestCollectSynonyms:
    """OLS4 spells the synonym field three different ways.

    Regression tests: only ``synonyms`` was read, so every term resolved via
    the /search endpoint came back with an empty synonym list and any SDRF
    using a term's common name instead of its primary label was reported as a
    label mismatch.
    """

    def test_terms_endpoint_key(self):
        assert _collect_synonyms({"synonyms": ["DSBU"]}) == ["DSBU"]

    def test_search_default_key(self):
        """/search without fieldList returns 'exact_synonyms'."""
        doc = {"label": "BuUrBu", "exact_synonyms": ["DSBU", "NHS-BuUrBu-NHS"]}
        assert _collect_synonyms(doc) == ["DSBU", "NHS-BuUrBu-NHS"]

    def test_search_fieldlist_key(self):
        """/search with fieldList=...synonym returns 'synonym'."""
        assert _collect_synonyms({"synonym": ["DSBU"]}) == ["DSBU"]

    def test_keys_are_merged_and_deduped(self):
        doc = {"synonyms": ["DSBU"], "exact_synonyms": ["DSBU", "other"]}
        assert _collect_synonyms(doc) == ["DSBU", "other"]

    def test_missing_and_empty_are_safe(self):
        assert _collect_synonyms({}) == []
        assert _collect_synonyms({"synonyms": None}) == []
        assert _collect_synonyms({"exact_synonyms": []}) == []

    def test_scalar_string_is_wrapped(self):
        assert _collect_synonyms({"synonym": "DSBU"}) == ["DSBU"]

    def test_doc_to_term_populates_synonyms_from_search_payload(self):
        """The real failure: a /search doc lost its synonyms entirely."""
        doc = {
            "iri": "http://purl.obolibrary.org/obo/XLMOD_02120",
            "label": "BuUrBu",
            "obo_id": "XLMOD:02120",
            "ontology_name": "xlmod",
            "exact_synonyms": ["DSBU", "Disuccinimidyl dibutyric urea"],
        }
        term = OLSClient._doc_to_term(doc)
        assert "DSBU" in term.synonyms
        # DSBU is what an SDRF author writes; BuUrBu is the primary label.
        assert _labels_match("DSBU", term.label, term.synonyms)


class TestAccessionToIri:
    def test_xlmod_resolves_via_term_endpoint(self):
        """XLMOD was absent from the IRI map, forcing the search fallback."""
        iri = OLSClient._accession_to_iri("XLMOD:02120", "xlmod")
        assert iri == "http://purl.obolibrary.org/obo/XLMOD_02120"

    def test_unknown_ontology_returns_none(self):
        assert OLSClient._accession_to_iri("NOPE:0001", "nope") is None


class TestAccessionResolution:
    """Regression tests: correct modification accessions came back as not found,
    and the hallucination check then told the annotator to delete them."""

    def test_unimod_uses_the_ols4_purl_iri(self):
        iri = OLSClient._accession_to_iri("UNIMOD:1", "unimod")
        assert iri == "http://purl.obolibrary.org/obo/UNIMOD_1"

    def test_psi_mod_has_an_iri(self):
        iri = OLSClient._accession_to_iri("MOD:02094", "mod")
        assert iri == "http://purl.obolibrary.org/obo/MOD_02094"

    def test_search_fallback_matches_underscore_short_form(self, monkeypatch):
        client = OLSClient()
        doc = {"iri": "http://purl.obolibrary.org/obo/UNIMOD_1", "label": "Acetyl",
               "short_form": "UNIMOD_1", "obo_id": "UNIMOD:1", "ontology_name": "unimod"}
        monkeypatch.setattr(client, "_get", lambda endpoint, params=None:
                            {"response": {"docs": [doc]}})
        term = client.get_term_by_search("UNIMOD:1")
        assert term is not None and term.label == "Acetyl"

    def test_search_fallback_rejects_a_different_term(self, monkeypatch):
        client = OLSClient()
        doc = {"iri": "http://purl.obolibrary.org/obo/UNIMOD_1006", "label": "other",
               "short_form": "UNIMOD_1006", "obo_id": "UNIMOD:1006", "ontology_name": "unimod"}
        monkeypatch.setattr(client, "_get", lambda endpoint, params=None:
                            {"response": {"docs": [doc]}})
        assert client.get_term_by_search("UNIMOD:1") is None

    def test_term_lookup_404_is_not_found(self, monkeypatch):
        import requests
        client = OLSClient()
        resp = requests.Response()
        resp.status_code = 404

        def raise_404(endpoint, params=None):
            raise requests.HTTPError(response=resp)
        monkeypatch.setattr(client, "_get", raise_404)
        assert client.get_term_by_accession("UNIMOD:99999") is None

    def test_term_lookup_outage_is_raised_not_hidden(self, monkeypatch):
        """A server error or dropped connection must not read as 'does not exist'."""
        import pytest
        import requests
        client = OLSClient()

        def boom(endpoint, params=None):
            raise requests.ConnectionError("reset")
        monkeypatch.setattr(client, "_get", boom)
        with pytest.raises(requests.RequestException):
            client.get_term_by_accession("UNIMOD:1")
