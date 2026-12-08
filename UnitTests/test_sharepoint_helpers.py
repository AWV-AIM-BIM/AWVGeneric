import pytest

from API.clients.sharepoint import report_bucket_name, report_sharepoint_url


def test_report_bucket_name_boundaries():
    assert report_bucket_name(0) == "0000-0099"
    assert report_bucket_name(42) == "0000-0099"
    assert report_bucket_name(99) == "0000-0099"
    assert report_bucket_name(100) == "0100-0199"
    assert report_bucket_name(157) == "0100-0199"
    assert report_bucket_name(1000) == "1000-1099"


def test_report_sharepoint_url():
    url = report_sharepoint_url(
        "https://example.com/site/",
        "Reports",
        42,
        "workbook.xlsx",
    )
    assert url == "https://example.com/site/Reports/0000-0099/workbook.xlsx"


def test_report_sharepoint_url_strips_trailing_slash():
    url = report_sharepoint_url("https://example.com/site", "Lib", 5, "f.xlsx")
    assert url == "https://example.com/site/Lib/0000-0099/f.xlsx"