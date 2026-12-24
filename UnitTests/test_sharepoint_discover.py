from unittest.mock import MagicMock, patch


from API.clients.sharepoint import SharepointClient, SharepointCredentials


def _make_client():
    with patch.object(SharepointClient, "_init_msal_app", return_value=MagicMock()):
        client = SharepointClient(
            credentials=SharepointCredentials(
                client_id="cid",
                tenant_id="tid",
                site_url="https://example.com/sites/root",
                client_secret="secret",
            ),
        )
    return client


class TestDiscoverExpectedBuckets:
    def test_no_reports_dirs_returns_empty(self, tmp_path):
        client = _make_client()
        assert client._discover_expected_buckets(tmp_path) == set()

    def test_reports_single_report(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        assert client._discover_expected_buckets(tmp_path) == {"0000-0099"}

    def test_reports_multiple_buckets(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        (reports / "Report0157").write_bytes(b"x")
        (reports / "Report1000").write_bytes(b"x")
        assert client._discover_expected_buckets(tmp_path) == {"0000-0099", "0100-0199", "1000-1099"}

    def test_archived_reports_scanned(self, tmp_path):
        client = _make_client()
        archived = tmp_path / "ArchivedReports"
        archived.mkdir()
        (archived / "Report1500").write_bytes(b"x")
        assert client._discover_expected_buckets(tmp_path) == {"1500-1599"}

    def test_ignores_non_report_files(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        (reports / "Notes.txt").write_bytes(b"x")
        (reports / "ReportABC").write_bytes(b"x")
        (reports / "Report0042.xlsx").write_bytes(b"x")
        assert client._discover_expected_buckets(tmp_path) == {"0000-0099"}

    def test_ignores_subdirectories(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        (reports / "subdir").mkdir()
        assert client._discover_expected_buckets(tmp_path) == {"0000-0099"}

    def test_bucket_boundary_99_and_100(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0099").write_bytes(b"x")
        (reports / "Report0100").write_bytes(b"x")
        assert client._discover_expected_buckets(tmp_path) == {"0000-0099", "0100-0199"}


class TestEnsureOverzicht:
    def test_returns_existing_overziect_case_insensitive(self, tmp_path):
        client = _make_client()
        existing = tmp_path / "OVERZICHT"
        existing.mkdir()
        result = client._ensure_overzicht(tmp_path)
        assert result == existing

    def test_creates_overzicht_when_missing(self, tmp_path):
        client = _make_client()
        result = client._ensure_overzicht(tmp_path)
        assert result == tmp_path / "Overzicht"
        assert result.is_dir()


class TestHasOverzichtWorkbook:
    def test_true_when_matching_workbook(self, tmp_path):
        client = _make_client()
        overview = tmp_path / "Overzicht"
        overview.mkdir()
        (overview / "[RSA] Overzicht rapporten.xlsx").write_bytes(b"x")
        assert client._has_overzicht_workbook(overview) is True

    def test_false_when_no_match(self, tmp_path):
        client = _make_client()
        overview = tmp_path / "Overzicht"
        overview.mkdir()
        (overview / "Other.xlsx").write_bytes(b"x")
        assert client._has_overzicht_workbook(overview) is False

    def test_false_when_empty(self, tmp_path):
        client = _make_client()
        overview = tmp_path / "Overzicht"
        overview.mkdir()
        assert client._has_overzicht_workbook(overview) is False


class TestEnsureLogsFolder:
    def test_creates_logs_when_missing(self, tmp_path):
        client = _make_client()
        client._ensure_logs_folder(tmp_path)
        assert (tmp_path / "logs").is_dir()

    def test_noop_when_exists(self, tmp_path):
        client = _make_client()
        (tmp_path / "logs").mkdir()
        client._ensure_logs_folder(tmp_path)
        assert (tmp_path / "logs").is_dir()


class TestEnsureBucketFolders:
    def test_false_when_no_buckets(self, tmp_path):
        client = _make_client()
        ok, reason = client._ensure_bucket_folders(tmp_path)
        assert ok is False
        assert "No expected buckets" in reason

    def test_creates_missing_buckets(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        ok, reason = client._ensure_bucket_folders(tmp_path)
        assert ok is True
        assert reason == ""
        assert (tmp_path / "0000-0099").is_dir()

    def test_noop_for_existing_bucket(self, tmp_path):
        client = _make_client()
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        (tmp_path / "0000-0099").mkdir()
        ok, _ = client._ensure_bucket_folders(tmp_path)
        assert ok is True


class TestValidateLocalMirror:
    def test_false_missing_overzicht_workbook(self, tmp_path):
        client = _make_client()
        ok, reason = client.validate_local_mirror(tmp_path)
        assert ok is False
        assert "Overzicht" in reason

    def test_false_no_buckets(self, tmp_path):
        client = _make_client()
        overview = tmp_path / "Overzicht"
        overview.mkdir()
        (overview / "Overzicht rapporten.xlsx").write_bytes(b"x")
        ok, reason = client.validate_local_mirror(tmp_path)
        assert ok is False
        assert "bucket" in reason.lower()

    def test_true_valid_layout(self, tmp_path):
        client = _make_client()
        overview = tmp_path / "Overzicht"
        overview.mkdir()
        (overview / "Overzicht rapporten.xlsx").write_bytes(b"x")
        reports = tmp_path / "Reports"
        reports.mkdir()
        (reports / "Report0042").write_bytes(b"x")
        ok, reason = client.validate_local_mirror(tmp_path)
        assert ok is True
        assert reason == "Local mirror layout is valid"


class TestIsSafeName:
    def test_safe_names(self):
        client = _make_client()
        assert client._is_safe_name("report.xlsx") is True
        assert client._is_safe_name("sub-folder") is True
        assert client._is_safe_name("0000-0099") is True

    def test_unsafe_names(self):
        client = _make_client()
        assert client._is_safe_name("") is False
        assert client._is_safe_name(".") is False
        assert client._is_safe_name("..") is False
        assert client._is_safe_name("a/b") is False
        assert client._is_safe_name("a\\b") is False


class TestIsExpectedRootFolderName:
    def test_overzicht(self):
        client = _make_client()
        assert client._is_expected_root_folder_name("overzicht") is True
        assert client._is_expected_root_folder_name("OVERZICHT") is True

    def test_bucket_pattern(self):
        client = _make_client()
        assert client._is_expected_root_folder_name("0000-0099") is True
        assert client._is_expected_root_folder_name("0100-0199") is True

    def test_not_expected(self):
        client = _make_client()
        assert client._is_expected_root_folder_name("archief") is False
        assert client._is_expected_root_folder_name("random") is False
        assert client._is_expected_root_folder_name("0000-99") is False


class TestIsTemporaryWorkbook:
    def test_true(self):
        client = _make_client()
        assert client._is_temporary_workbook("report_tmp_.xlsx") is True
        assert client._is_temporary_workbook("~$Book1.xlsx") is True
        assert client._is_temporary_workbook("data.lock") is True

    def test_false(self):
        client = _make_client()
        assert client._is_temporary_workbook("report.xlsx") is False


class TestShouldSkip:
    def test_skip_set(self):
        client = _make_client()
        assert client._should_skip("archief") is True
        assert client._should_skip("logs") is True
        assert client._should_skip("staged_summaries") is True

    def test_not_skip(self):
        client = _make_client()
        assert client._should_skip("report.xlsx") is False


class TestParseSiteUrls:
    def test_no_sites_segment(self):
        client = _make_client()
        site, subsite = client._parse_site_urls("https://example.com/")
        assert site == "https://example.com/"
        assert subsite is None

    def test_single_path_segment(self):
        client = _make_client()
        site, subsite = client._parse_site_urls("https://example.com/sites/root")
        assert site == "https://example.com/sites/root"
        assert subsite is None

    def test_nested_path_segment(self):
        client = _make_client()
        site, subsite = client._parse_site_urls("https://example.com/sites/root/sub")
        assert site == "https://example.com/sites/root"
        assert subsite == "root/sub"


class TestGetDocumentLibraryByName:
    def test_returns_matching_library(self):
        client = _make_client()
        client._get_site_id = MagicMock(return_value="site-id")
        client._get_headers = MagicMock(return_value={"Authorization": "Bearer tok"})
        client._session = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "value": [
                {"name": "Other", "id": "id-1"},
                {"name": "Reports", "id": "id-reports"},
            ]
        }
        client._session.get.return_value = resp

        result = client.get_document_library_by_name("Reports")
        assert result == {"name": "Reports", "id": "id-reports"}

    def test_returns_none_when_not_found(self):
        client = _make_client()
        client._get_site_id = MagicMock(return_value="site-id")
        client._get_headers = MagicMock(return_value={"Authorization": "Bearer tok"})
        client._session = MagicMock()
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"value": [{"name": "Other", "id": "id-1"}]}
        client._session.get.return_value = resp

        assert client.get_document_library_by_name("Missing") is None
