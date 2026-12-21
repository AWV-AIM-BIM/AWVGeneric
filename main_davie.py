#!/usr/bin/env python3
"""
DAVIE Client Demo - Example usage of the AWVGeneric DavieClient.

This script demonstrates the main workflows:
1. Create aanlevering (contractor/employee/controlefiche)
2. Upload files and finalize with polling
3. Request as-is exports and download results
4. Resume interrupted runs
5. List resumable aanleveringen
6. Download error files and reports

Run with:
    python main_davie.py

Environment variables (or settings file):
    - AWV_ENV: PRD | DEV | TEI | AIM
    - AWV_AUTH_TYPE: JWT | CERT | COOKIE
    - AWV_SETTINGS_FILE: path to settings JSON
    - AWV_COOKIE: cookie string for COOKIE auth

See config/settings_AWV_applications.json.example for configuration.
"""

import logging
import sys
from pathlib import Path

from API import AWVAppAuthenticator
from API.auth.enums import AuthType, Environment
from API.clients.davie import DavieClient
from API.clients.davie.davie_domain import (
    AanleveringCreatieMedewerker,
    AanleveringCreatieOpdrachtnemer,
    AsIsAanvraagCreatie,
)
from API.clients.davie.enums import (
    AanleveringStatus,
    AanleveringSubstatus,
    ExportType,
    LevelOfGeometry,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


class DryRunError(RuntimeError):
    """Raised when demo runs in dry-run mode without credentials."""

    def __init__(self):
        super().__init__(
            "Dry-run mode: No API calls will be made. "
            "Set dry_run=False and configure config/settings_AWV_applications.json "
            "with valid credentials to run against real API."
        )


def setup_client(dry_run: bool = False) -> DavieClient:
    """Initialize DavieClient using AWVAppAuthenticator (preferred approach)."""
    if dry_run:
        raise DryRunError()

    # Option 1: Using AWVAppAuthenticator (recommended)
    auth = AWVAppAuthenticator(
        env=Environment.TEI,  # or DEV, TEI, AIM
        auth_type=AuthType.JWT,  # or JWT, CERT
        settings_filename="settings_AWV_applications.json",  # auto-discovered in ../config/
    )
    davie = auth.davie(
        persistence_type="sqlite",  # sqlite | dict | shelve
        persistence_path=Path("./davie_state.db"),  # optional
        prune_after_days=7,  # auto-prune terminal entries after 7 days
    )
    return davie


def demo_create_and_finalize(davie: DavieClient):
    """Demo: Create contractor aanlevering, upload file, finalize and wait."""
    logger.info("\n%s\nDEMO: Create Contractor Aanlevering + Finalize\n%s", "=" * 60, "=" * 60)

    # 1. Create aanlevering (opdrachtnemer = contractor)
    aanlevering = davie.create_aanlevering(
        AanleveringCreatieOpdrachtnemer(
            ondernemingsnummer="0687738908",  # your company number
            besteknummer="1M2D8F/19/42",  # contract number
            dossiernummer="X21/0/480",  # dossier number
            referentie="Mijn levering",  # your reference
            dienstbevelnummer="DB-2024-001",  # optional
            nota="Optionele nota",  # optional
        )
    )

    logger.info("Aanlevering aangemaakt: %s (%s)", aanlevering.nummer, aanlevering.id)
    logger.info("  Status: %s / %s", aanlevering.status, aanlevering.substatus)

    # 2. Upload file (supports chunked upload for large files)
    # Create a dummy file for demo
    test_file = Path("data.geojson")
    if not test_file.exists():
        test_file.write_text('{"type": "FeatureCollection", "features": []}')
        logger.info("Created dummy file: %s", test_file)

    davie.upload_file(aanlevering.id, test_file)
    logger.info("Bestand geüpload: %s", test_file.name)

    # 3. Finalize and poll until done (blocking with progress callback)
    def on_progress(status: AanleveringStatus | None, substatus: AanleveringSubstatus | None, elapsed: int):
        status_str = status.value if status else "UNKNOWN"
        substatus_str = substatus.value if substatus else "UNKNOWN"
        logger.info("  [%ss] %s / %s", elapsed, status_str, substatus_str)

    try:
        success = davie.finalize_and_wait(
            id=aanlevering.id,
            interval=5,  # poll every 10 seconds
            on_progress=on_progress,
        )
        if success:
            logger.info("✓ Aanlevering succesvol aangeboden!")
    except RuntimeError:
        logger.exception("✗ Finalisatie mislukt")
    else:
        return aanlevering


def demo_employee_aanlevering(davie: DavieClient):
    """Demo: Create employee (medewerker) aanlevering."""
    logger.info("\n%s\nDEMO: Create Employee Aanlevering\n%s", "=" * 60, "=" * 60)

    aanlevering = davie.create_aanlevering_employee(
        AanleveringCreatieMedewerker(
            verificatorId="6c2b7c0a-11a9-443a-a96b-a1bec249c629",  # UUID of verificator
            niveau="LOG-1",
            referentie="Interne levering",
            # besteknummer="1M2D8F/19/42",           # optional
            # dossiernummer="X21/0/480",             # optional
            # nota="Interne nota",                   # optional
        )
    )

    logger.info("Medewerker aanlevering: %s (%s)", aanlevering.nummer, aanlevering.id)
    return aanlevering


def demo_controlefiche_aanlevering(davie: DavieClient):
    """Demo: Create controlefiche aanlevering."""
    logger.info("\n%s\nDEMO: Create Controlefiche Aanlevering\n%s", "=" * 60, "=" * 60)

    aanlevering = davie.create_aanlevering_controlefiche(
        referentie="Controlefiche 123",
        ondernemingsnummer="0687738908",  # optional
        besteknummer="1M2D8F/19/42",  # optional
        dienstbevelnummer="DB-2024-001",  # optional
        dossiernummer="X21/0/480",  # optional
    )

    logger.info("Controlefiche aanlevering: %s (%s)", aanlevering.nummer, aanlevering.id)
    return aanlevering


def demo_as_is_export(davie: DavieClient, aanlevering_id: str):
    """Demo: Request as-is export, poll and auto-download."""
    logger.info("\n%s\nDEMO: As-Is Export → Poll → Download\n%s", "=" * 60, "=" * 60)

    # Request as-is export
    as_is_aanvraag = davie.create_aanvraag_as_is(
        aanlevering_id=aanlevering_id,
        creatie=AsIsAanvraagCreatie(
            assetTypes=[
                "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#WVLichtmast",
                "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Laagspanningsbord",
            ],
            exportType=ExportType.JSON,  # or CSV, XLSX, SDF, GEOJSON
            levelOfGeometry=LevelOfGeometry.ALLES,
            geometrie="POLYGON((110000 185000, 111000 185000, 111000 190000, 110000 190000, 110000 185000))",
            emailAdres="mijn@email.be",  # optional notification
        ),
    )

    logger.info("As-is aanvraag aangemaakt: %s", as_is_aanvraag.id)

    # Poll and auto-download when ready
    def on_progress(status: AanleveringStatus | None, substatus: AanleveringSubstatus | None, elapsed: int):
        status_str = status.value if status else "UNKNOWN"
        substatus_str = substatus.value if substatus else "UNKNOWN"
        logger.info("  [%ss] %s / %s", elapsed, status_str, substatus_str)

    file_path = davie.wait_and_download_as_is_result(
        aanlevering_id=aanlevering_id,
        interval=5,
        dir_path=Path("./exports"),
        on_progress=on_progress,
    )

    if file_path:
        logger.info("✓ Export gedownload: %s", file_path)
    else:
        logger.error("✗ Export download mislukt")

    return file_path


def demo_upload_downloaded_file(davie: DavieClient, aanlevering_id: str, file_path: Path | None):
    """Demo: Upload the previously downloaded file back to the same aanlevering.

    Uploading the same file should result in 0 changes (idempotent).
    """
    logger.info("\n%s\nDEMO: Upload Downloaded File (should be idempotent)\n%s", "=" * 60, "=" * 60)

    if not file_path or not file_path.exists():
        logger.warning("⚠ No file to upload (as-is export failed or skipped)")
        return

    logger.info("Uploading %s back to aanlevering %s...", file_path.name, aanlevering_id)
    davie.upload_file(aanlevering_id, file_path)
    logger.info("✓ Bestand opnieuw geüpload: %s", file_path.name)


def demo_resume(davie: DavieClient):
    """Demo: Resume interrupted run."""
    logger.info("\n%s\nDEMO: Resume Latest Aanlevering\n%s", "=" * 60, "=" * 60)

    def on_progress(status: AanleveringStatus | None, substatus: AanleveringSubstatus | None, elapsed: int):
        status_str = status.value if status else "UNKNOWN"
        substatus_str = substatus.value if substatus else "UNKNOWN"
        logger.info("  [%ss] %s / %s", elapsed, status_str, substatus_str)

    try:
        success = davie.resume_latest_aanlevering(
            interval=5,
            dir_path=Path("./exports"),
            on_progress=on_progress,
        )
        if success:
            logger.info("✓ Aanlevering succesvol hervat en voltooid!")
        else:
            logger.error("✗ Hervatten mislukt")
    except RuntimeError as e:
        logger.warning("Geen resumable aanlevering: %s", e)


def demo_list_resumable(davie: DavieClient):
    """Demo: List all resumable aanleveringen."""
    logger.info("\n%s\nDEMO: List Resumable Aanleveringen\n%s", "=" * 60, "=" * 60)

    resumable = davie.list_resumable_aanleveringen()

    if not resumable:
        logger.info("Geen resumable aanleveringen gevonden.")
        return

    for entry in resumable:
        status_str = entry["status"].value if entry["status"] else "UNKNOWN"
        substatus_str = entry["substatus"].value if entry["substatus"] else "UNKNOWN"
        logger.info("  %s - %s / %s", entry["nummer"] or entry["id"], status_str, substatus_str)
        if entry.get("restartable"):
            logger.warning("    ⚠ Restartable (gefaald, kan opnieuw uploaden)")
        if entry.get("as_is_aanvraag"):
            logger.info("    📦 As-is export: %s", entry["as_is_aanvraag"].value)


def demo_get_resumable_aanlevering(davie: DavieClient, identifier: str):
    """Demo: Get specific resumable aanlevering by UUID or DA-nummer."""
    logger.info("\n%s\nDEMO: Get Resumable Aanlevering (%s)\n%s", "=" * 60, identifier, "=" * 60)

    try:
        resumable = davie.get_resumable_aanlevering(identifier)
        logger.info("Gevonden: %s (%s)", resumable.nummer, resumable.id)
        logger.info("  Status: %s / %s", resumable.status, resumable.substatus)
        logger.info("  Restartable: %s", resumable.is_restartable)

        if resumable.is_restartable:
            # Re-upload corrected file and finalize
            logger.info("  → Aanlevering is gefaald. Corrigeer bestand en upload opnieuw.")
            # resumable.upload_file(Path("corrected.geojson"))
            # resumable.finalize_and_wait(interval=10)

    except ValueError as e:
        logger.warning("Niet gevonden: %s", e)


def demo_download_errors(davie: DavieClient, aanlevering_id: str):
    """Demo: Download error files and reports."""
    logger.info("\n%s\nDEMO: Download Error Files & Reports\n%s", "=" * 60, "=" * 60)

    errors_dir = Path("./errors")
    errors_dir.mkdir(exist_ok=True)

    reports_dir = Path("./reports")
    reports_dir.mkdir(exist_ok=True)

    mapping_dir = Path("./mapping")
    mapping_dir.mkdir(exist_ok=True)

    # Download validation errors
    davie.download_validatiefouten(
        aanlevering_id=aanlevering_id,
        file_name="validatiefouten.json",
        dir_path=errors_dir,
    )
    logger.info("Validatiefouten gedownload: %s", errors_dir / "validatiefouten.json")

    # Download doorstroming errors
    davie.download_doorstromingfouten(
        aanlevering_id=aanlevering_id,
        file_name="doorstromingfouten.json",
        dir_path=errors_dir,
    )
    logger.info("Doorstromingfouten gedownload: %s", errors_dir / "doorstromingfouten.json")

    # Download doorstroming ID mapping
    davie.download_doorstroming_id_mapping(
        aanlevering_id=aanlevering_id,
        file_name="id_mapping.csv",
        dir_path=mapping_dir,
    )
    logger.info("ID mapping gedownload: %s", mapping_dir / "id_mapping.csv")

    # Download verification report
    davie.download_verificatierapport(
        aanlevering_id=aanlevering_id,
        file_name="verificatierapport.pdf",
        dir_path=reports_dir,
    )
    logger.info("Verificatierapport gedownload: %s", reports_dir / "verificatierapport.pdf")


def demo_file_operations(davie: DavieClient, aanlevering_id: str):
    """Demo: List and delete files from aanlevering."""
    logger.info("\n%s\nDEMO: File Operations\n%s", "=" * 60, "=" * 60)

    # List files (losse validatie)
    try:
        losse_validatie = davie.get_losse_validatie(aanlevering_id)
        bestanden = davie.list_losse_validatie_bestanden(aanlevering_id)
        logger.info("Losse validatie bestanden (%s):", len(bestanden))
        for b in bestanden:
            bestand = b.bestand
            logger.info(
                "  %s (%s) - %s",
                bestand.bestandsnaam,
                bestand.id,
                bestand.bestandMetadata.get("contentType", "unknown"),
            )
    except Exception as e:  # noqa: BLE001 - demo script: report and continue
        logger.warning("Geen losse validatie beschikbaar: %s", e)


def main():
    """Main demo runner."""
    logger.info("DAVIE Client Demo")
    logger.info("=" * 60)

    # Initialize client - use dry_run=True for demo without credentials
    dry_run = False  # Set to False to run against real API
    try:
        davie = setup_client(dry_run=dry_run)
        logger.info("✓ Client geïnitialiseerd")
    except DryRunError as e:
        logger.info("ℹ %s", e)
        logger.info("\nTo run against real API:")
        logger.info("  1. Set dry_run = False in main()")
        logger.info("  2. Create config/settings_AWV_applications.json with:")
        logger.info("     - authType: COOKIE | JWT | CERT")
        logger.info("     - env: PRD | DEV | TEI | AIM")
        logger.info("     - cookie / jwtKeyPath / certPath / certPassword")
        logger.info("  3. Ensure you have network access to DAVIE API")
        return
    except Exception:  # noqa: BLE001 - demo script: report and abort
        logger.exception("✗ Client initialisatie mislukt")
        sys.exit(1)

    aanlevering = None

    try:
        # Run demos (uncomment as needed)
        # aanlevering = demo_create_and_finalize(davie)
        aanlevering = demo_employee_aanlevering(davie)
        # demo_controlefiche_aanlevering(davie)

        # Demo offline operations (no API calls needed)
        demo_list_resumable(davie)

        if aanlevering:
            downloaded_file = demo_as_is_export(davie, aanlevering.id)
            demo_upload_downloaded_file(davie, aanlevering.id, downloaded_file)
            # demo_download_errors(davie, aanlevering.id)
            # demo_file_operations(davie, aanlevering.id)

            demo_get_resumable_aanlevering(davie, aanlevering.id)
            demo_get_resumable_aanlevering(davie, aanlevering.nummer or aanlevering.id)

        # demo_resume(davie)  # Requires an interrupted run to resume

    except RuntimeError as e:
        error_msg = str(e)
        if "404" in error_msg or "401" in error_msg or "403" in error_msg:
            logger.warning("\n⚠ API Error: %s", e)
            logger.info("   This usually means:")
            logger.info("   - Wrong environment (try DEV/TEI instead of PRD)")
            logger.info("   - Invalid/missing authentication")
            logger.info("   - API endpoint changed")
        elif "onvoldoende rechten" in error_msg:
            logger.warning("\n⚠ Permission Error: %s", e)
            logger.info("   Your cookie/account doesn't have sufficient rights to create")
            logger.info("   this type of aanlevering. Try a different account or")
            logger.info("   use an environment where you have the right permissions.")
        elif "type van aanmaken" in error_msg:
            logger.warning("\n⚠ Type Error: %s", e)
            logger.info("   The API couldn't process the aanlevering type.")
            logger.info("   This may be a permission issue or the type may not be")
            logger.info("   supported for your account.")
        else:
            logger.exception("\n✗ Runtime error")
    except Exception:  # noqa: BLE001 - demo script: report any failure
        logger.exception("\n✗ Unexpected error")

    finally:
        davie.close()
        logger.info("\n✓ Client gesloten")


if __name__ == "__main__":
    main()
