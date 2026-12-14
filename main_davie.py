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
    print("\n" + "=" * 60)
    print("DEMO: Create Contractor Aanlevering + Finalize")
    print("=" * 60)

    # 1. Create aanlevering (opdrachtnemer = contractor)
    aanlevering = davie.create_aanlevering(
        ondernemingsnummer="0687738908",   # your company number
        besteknummer="1M2D8F/19/42",       # contract number
        dossiernummer="X21/0/480",         # dossier number
        referentie="Mijn levering",        # your reference
        dienstbevelnummer="DB-2024-001",   # optional
        nota="Optionele nota",             # optional
    )

    print(f"Aanlevering aangemaakt: {aanlevering.nummer} ({aanlevering.id})")
    print(f"  Status: {aanlevering.status} / {aanlevering.substatus}")

    # 2. Upload file (supports chunked upload for large files)
    # Create a dummy file for demo
    test_file = Path("data.geojson")
    if not test_file.exists():
        test_file.write_text('{"type": "FeatureCollection", "features": []}')
        print(f"Created dummy file: {test_file}")

    davie.upload_file(aanlevering.id, test_file)
    print(f"Bestand geüpload: {test_file.name}")

    # 3. Finalize and poll until done (blocking with progress callback)
    def on_progress(status: AanleveringStatus | None, substatus: AanleveringSubstatus | None, elapsed: int):
        status_str = status.value if status else "UNKNOWN"
        substatus_str = substatus.value if substatus else "UNKNOWN"
        print(f"  [{elapsed}s] {status_str} / {substatus_str}")

    try:
        success = davie.finalize_and_wait(
            id=aanlevering.id,
            interval=5,  # poll every 10 seconds
            on_progress=on_progress,
        )
        if success:
            print("✓ Aanlevering succesvol aangeboden!")
        return aanlevering
    except RuntimeError as e:
        print(f"✗ Finalisatie mislukt: {e}")
        return aanlevering


def demo_employee_aanlevering(davie: DavieClient):
    """Demo: Create employee (medewerker) aanlevering."""
    print("\n" + "=" * 60)
    print("DEMO: Create Employee Aanlevering")
    print("=" * 60)

    aanlevering = davie.create_aanlevering_employee(
        verificator_id="6c2b7c0a-11a9-443a-a96b-a1bec249c629",  # UUID of verificator
        niveau="LOG-1",
        referentie="Interne levering",
        # besteknummer="1M2D8F/19/42",           # optional
        # dossiernummer="X21/0/480",             # optional
        # nota="Interne nota",                   # optional
    )

    print(f"Medewerker aanlevering: {aanlevering.nummer} ({aanlevering.id})")
    return aanlevering


def demo_controlefiche_aanlevering(davie: DavieClient):
    """Demo: Create controlefiche aanlevering."""
    print("\n" + "=" * 60)
    print("DEMO: Create Controlefiche Aanlevering")
    print("=" * 60)

    aanlevering = davie.create_aanlevering_controlefiche(
        referentie="Controlefiche 123",
        ondernemingsnummer="0687738908",       # optional
        besteknummer="1M2D8F/19/42",           # optional
        dienstbevelnummer="DB-2024-001",       # optional
        dossiernummer="X21/0/480",             # optional
    )

    print(f"Controlefiche aanlevering: {aanlevering.nummer} ({aanlevering.id})")
    return aanlevering


def demo_as_is_export(davie: DavieClient, aanlevering_id: str):
    """Demo: Request as-is export, poll and auto-download."""
    print("\n" + "=" * 60)
    print("DEMO: As-Is Export → Poll → Download")
    print("=" * 60)

    # Request as-is export
    as_is_aanvraag = davie.create_aanvraag_as_is(
        aanlevering_id=aanlevering_id,
        asset_types=[
            "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#WVLichtmast",
            "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Laagspanningsbord",
        ],
        export_type=ExportType.JSON,           # or CSV, XLSX, SDF, GEOJSON
        l_o_g=LevelOfGeometry.ALLES,
        geometrie="POLYGON((110000 185000, 111000 185000, 111000 190000, 110000 190000, 110000 185000))",
        email="mijn@email.be",                  # optional notification
    )

    print(f"As-is aanvraag aangemaakt: {as_is_aanvraag.id}")

    # Poll and auto-download when ready
    def on_progress(status: AanleveringStatus | None, substatus: AanleveringSubstatus | None, elapsed: int):
        status_str = status.value if status else "UNKNOWN"
        substatus_str = substatus.value if substatus else "UNKNOWN"
        print(f"  [{elapsed}s] {status_str} / {substatus_str}")

    file_path = davie.wait_and_download_as_is_result(
        aanlevering_id=aanlevering_id,
        interval=5,
        dir_path=Path("./exports"),
        on_progress=on_progress,
    )

    if file_path:
        print(f"✓ Export gedownload: {file_path}")
    else:
        print("✗ Export download mislukt")


def demo_resume(davie: DavieClient):
    """Demo: Resume interrupted run."""
    print("\n" + "=" * 60)
    print("DEMO: Resume Latest Aanlevering")
    print("=" * 60)

    def on_progress(status: AanleveringStatus | None, substatus: AanleveringSubstatus | None, elapsed: int):
        status_str = status.value if status else "UNKNOWN"
        substatus_str = substatus.value if substatus else "UNKNOWN"
        print(f"  [{elapsed}s] {status_str} / {substatus_str}")

    try:
        success = davie.resume_latest_aanlevering(
            interval=5,
            dir_path=Path("./exports"),
            on_progress=on_progress,
        )
        if success:
            print("✓ Aanlevering succesvol hervat en voltooid!")
        else:
            print("✗ Hervatten mislukt")
    except RuntimeError as e:
        print(f"Geen resumable aanlevering: {e}")


def demo_list_resumable(davie: DavieClient):
    """Demo: List all resumable aanleveringen."""
    print("\n" + "=" * 60)
    print("DEMO: List Resumable Aanleveringen")
    print("=" * 60)

    resumable = davie.list_resumable_aanleveringen()

    if not resumable:
        print("Geen resumable aanleveringen gevonden.")
        return

    for entry in resumable:
        status_str = entry['status'].value if entry['status'] else "UNKNOWN"
        substatus_str = entry['substatus'].value if entry['substatus'] else "UNKNOWN"
        print(f"  {entry['nummer'] or entry['id']} - {status_str} / {substatus_str}")
        if entry.get('restartable'):
            print("    ⚠ Restartable (gefaald, kan opnieuw uploaden)")
        if entry.get('as_is_aanvraag'):
            print(f"    📦 As-is export: {entry['as_is_aanvraag'].value}")


def demo_get_resumable_aanlevering(davie: DavieClient, identifier: str):
    """Demo: Get specific resumable aanlevering by UUID or DA-nummer."""
    print("\n" + "=" * 60)
    print(f"DEMO: Get Resumable Aanlevering ({identifier})")
    print("=" * 60)

    try:
        resumable = davie.get_resumable_aanlevering(identifier)
        print(f"Gevonden: {resumable.nummer} ({resumable.id})")
        print(f"  Status: {resumable.status} / {resumable.substatus}")
        print(f"  Restartable: {resumable.is_restartable}")

        if resumable.is_restartable:
            # Re-upload corrected file and finalize
            print("  → Aanlevering is gefaald. Corrigeer bestand en upload opnieuw.")
            # resumable.upload_file(Path("corrected.geojson"))
            # resumable.finalize_and_wait(interval=10)

    except ValueError as e:
        print(f"Niet gevonden: {e}")


def demo_download_errors(davie: DavieClient, aanlevering_id: str):
    """Demo: Download error files and reports."""
    print("\n" + "=" * 60)
    print("DEMO: Download Error Files & Reports")
    print("=" * 60)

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
    print(f"Validatiefouten gedownload: {errors_dir / 'validatiefouten.json'}")

    # Download doorstroming errors
    davie.download_doorstromingfouten(
        aanlevering_id=aanlevering_id,
        file_name="doorstromingfouten.json",
        dir_path=errors_dir,
    )
    print(f"Doorstromingfouten gedownload: {errors_dir / 'doorstromingfouten.json'}")

    # Download doorstroming ID mapping
    davie.download_doorstroming_id_mapping(
        aanlevering_id=aanlevering_id,
        file_name="id_mapping.csv",
        dir_path=mapping_dir,
    )
    print(f"ID mapping gedownload: {mapping_dir / 'id_mapping.csv'}")

    # Download verification report
    davie.download_verificatierapport(
        aanlevering_id=aanlevering_id,
        file_name="verificatierapport.pdf",
        dir_path=reports_dir,
    )
    print(f"Verificatierapport gedownload: {reports_dir / 'verificatierapport.pdf'}")


def demo_file_operations(davie: DavieClient, aanlevering_id: str):
    """Demo: List and delete files from aanlevering."""
    print("\n" + "=" * 60)
    print("DEMO: File Operations")
    print("=" * 60)

    # List files (losse validatie)
    try:
        losse_validatie = davie.get_losse_validatie(aanlevering_id)
        bestanden = davie.list_losse_validatie_bestanden(aanlevering_id)
        print(f"Losse validatie bestanden ({len(bestanden)}):")
        for b in bestanden:
            bestand = b.bestand
            print(f"  {bestand.bestandsnaam} ({bestand.id}) - {bestand.bestandMetadata.get('contentType', 'unknown')}")
    except Exception as e:
        print(f"Geen losse validatie beschikbaar: {e}")


def main():
    """Main demo runner."""
    print("DAVIE Client Demo")
    print("=" * 60)

    # Initialize client - use dry_run=True for demo without credentials
    dry_run = False  # Set to False to run against real API
    try:
        davie = setup_client(dry_run=dry_run)
        print("✓ Client geïnitialiseerd")
    except DryRunError as e:
        print(f"ℹ {e}")
        print("\nTo run against real API:")
        print("  1. Set dry_run = False in main()")
        print("  2. Create config/settings_AWV_applications.json with:")
        print("     - authType: COOKIE | JWT | CERT")
        print("     - env: PRD | DEV | TEI | AIM")
        print("     - cookie / jwtKeyPath / certPath / certPassword")
        print("  3. Ensure you have network access to DAVIE API")
        return
    except Exception as e:
        print(f"✗ Client initialisatie mislukt: {e}")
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
            demo_as_is_export(davie, aanlevering.id)
            # demo_download_errors(davie, aanlevering.id)
            # demo_file_operations(davie, aanlevering.id)
            pass

        if aanlevering:
            demo_get_resumable_aanlevering(davie, aanlevering.id)
            demo_get_resumable_aanlevering(davie, aanlevering.nummer or aanlevering.id)

        # demo_resume(davie)  # Requires an interrupted run to resume

    except RuntimeError as e:
        error_msg = str(e)
        if "404" in error_msg or "401" in error_msg or "403" in error_msg:
            print(f"\n⚠ API Error: {e}")
            print("   This usually means:")
            print("   - Wrong environment (try DEV/TEI instead of PRD)")
            print("   - Invalid/missing authentication")
            print("   - API endpoint changed")
        elif "onvoldoende rechten" in error_msg:
            print(f"\n⚠ Permission Error: {e}")
            print("   Your cookie/account doesn't have sufficient rights to create")
            print("   this type of aanlevering. Try a different account or")
            print("   use an environment where you have the right permissions.")
        elif "type van aanmaken" in error_msg:
            print(f"\n⚠ Type Error: {e}")
            print("   The API couldn't process the aanlevering type.")
            print("   This may be a permission issue or the type may not be")
            print("   supported for your account.")
        else:
            print(f"\n✗ Runtime error: {e}")
    except Exception as e:
        print(f"\n✗ Unexpected error: {type(e).__name__}: {e}")

    finally:
        davie.close()
        print("\n✓ Client gesloten")


if __name__ == "__main__":
    main()