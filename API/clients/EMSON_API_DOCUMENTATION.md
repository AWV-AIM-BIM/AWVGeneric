# EMSON API Documentation for AI Agents

## Overview

This document describes the EMSON API as implemented in `/home/davidlinux/PycharmProjects/AWVGeneric/API/clients/emson.py` and maps it to the official EMSON API documentation.

**Base URL**: `https://apps.mow.vlaanderen.be/emson/` (or environment-specific)

**Authentication**: JWT or `X-AWV-VO-ID` header

**Client Class**: `EMSONClient` in `API/clients/emson.py`

---

## Implemented Endpoints in Code

| Method | Endpoint | Implemented In | Description |
|--------|----------|----------------|-------------|
| `GET` | `/api/otl/assetrelaties` | `test_connection()` | Health check |
| `GET` | `/api/otl/assets/{uuid}` | `get_asset_by_uuid()` | Get single asset by UUID |
| `GET` | `/api/otl/assetrelaties/{uuid}` | `get_assetrelatie_by_uuid()` | Get single assetrelatie by UUID |
| `POST` | `/api/otl/assets/search` | `get_assets_by_filter()` / `get_resource_by_cursor("assets", ...)` | Search assets with filters |
| `POST` | `/api/otl/assetrelaties/search` | `get_assetrelaties_by_filter()` / `get_resource_by_cursor("assetrelaties", ...)` | Search assetrelaties with filters |

---

## Cursor-Based Pagination (Implemented)

The client uses **cursor-based pagination** via `get_resource_by_cursor()`:

```python
# Internal implementation (emson.py:64-94)
query = Query(
    filters=filters or {},
    size=page_size,
    fromCursor=cursor,
    orderByProperty=order_by_property,
    orderByDirection=order_by_direction,
)
while True:
    response = requester.post(url=f"api/otl/{resource}/search", data=query.json())
    data = response.json().get("@graph", [])
    cursor = response.headers.get("em-paging-next-cursor")
    yield cursor, data
    if cursor is None:
        break
    query.fromCursor = cursor
```

**Parameters**:
- `size`: Page size (default 100, max 1000)
- `fromCursor`: Cursor from previous response header `em-paging-next-cursor`
- `orderByProperty`: Field to sort by
- `orderByDirection`: `ASC` or `DESC`
- `crs`: Coordinate reference system (default "3812" - Belgian Lambert 2008)

---

## Filter Syntax for Asset Search (POST /api/otl/assets/search)

The `filters` dict in the `Query` dataclass is sent as JSON body. The AI agent **must construct this dict**.

### ⭐ Simple Top-Level Filters (Recommended - Fastest)

These are direct fields in the `filters` object - **much simpler and faster** than the nested `attributen` array.

| Filter Key | Description | Type | Example |
|------------|-------------|------|---------|
| `uuid` | UUID van asset | string \| string[] | `"1a3fc57b-18ec-4538-b01a-da2d9b70fb0b"` |
| `id` | UUID van asset (alias) | string \| string[] | `["uuid1", "uuid2"]` |
| `aimId` | AIM-ID van asset | string \| string[] | `"1a3fc57b-18ec-4538-b01a-da2d9b70fb0b-aW5zdGFsbGF0aWUjU29tZXRoaW5n"` |
| `naam` | Naam van asset | string | `"Test asset naam"` |
| `actief` | Actief of niet? | `"true" \| "false"` | `"true"` |
| `typeUri` | URI van het type van de asset | string \| string[] | `"https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#WVLichtmast"` |
| `typeUuid` | UUID van het type van de asset | string \| string[] | `"dc7f1b4e-7300-434f-a014-4353d274a67f"` |
| `intersect` | Intersect met geometry van asset | WKT string | `"POLYGON ((143866 169231, ...))"` |
| `aangemaaktInContext` | Asset aangemaakt in context | string \| string[] | `"49bc110f-6801-4340-9808-0bb7bbae3e81"` |
| `gewijzigdInContext` | Asset gewijzigd in context | string \| string[] | `"8b4df1a3-71f5-4d09-bcf7-46459cd30c65"` |

**Example - Search by typeUri (fastest for asset types):**
```json
{
  "filters": {
    "typeUri": "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom",
    "actief": "true"
  }
}
```

**Example - Search by typeUuid:**
```json
{
  "filters": {
    "typeUuid": "dc7f1b4e-7300-434f-a014-4353d274a67f"
  }
}
```

**Example - Multiple typeUris (OR):**
```json
{
  "filters": {
    "typeUri": [
      "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom",
      "https://grp.data.wegenenverkeer.be/ns/installatie#IMKLManhole"
    ],
    "actief": "true"
  }
}
```

**Example - Search by naam (partial match?):**
```json
{
  "filters": {
    "naam": "WW0286"
  }
}
```

**Example - Search by UUID(s):**
```json
{
  "filters": {
    "uuid": ["uuid1", "uuid2", "uuid3"]
  }
}
```

**Example - Spatial intersect:**
```json
{
  "filters": {
    "intersect": "POLYGON ((143866 169231, 143867 169231, 143867 169232, 143866 169232, 143866 169231))",
    "typeUuid": "dc7f1b4e-7300-434f-a014-4353d274a67f"
  }
}
```

These can be **combined with nested filters** (`attributen`, `heeftBetrokkene`, `bestekKoppeling`) in the same request.

---

### 1. Filter op attributen (Attribute Filters) - *For complex attribute queries*

Search on any asset attribute. Supports single filter or array of filters (AND logic).

**Structure**:
```json
{
  "attributen": [
    {
      "uri": "https://loc.data.wegenenverkeer.be/ns/implementatieelement#Locatie.puntlocatie>adres>straat",
      "operator": "LIKE",
      "waarde": "Test%"
    },
    {
      "uri": "https://loc.data.wegenenverkeer.be/ns/implementatieelement#Locatie.puntlocatie>adres>gemeente",
      "operator": "IN",
      "waarde": ["Antwerpen", "Borsbeek"],
      "negatie": true
    }
  ]
}
```

**Operators**:
| Operator | Description | `waarde` Type |
|----------|-------------|---------------|
| `EQ` | Equals | string |
| `CONTAINS` | Contains substring | string |
| `GT` | Greater than | string/number |
| `GTE` | Greater than or equal | string/number |
| `LT` | Less than | string/number |
| `LTE` | Less than or equal | string/number |
| `IN` | In array | string[] |
| `STARTS_WITH` | Starts with | string |
| `INTERSECTS` | Spatial intersect | **NOT SUPPORTED** |
| `LIKE` | SQL LIKE pattern (% wildcard) | string |
| `ILIKE` | Case-insensitive LIKE | string |

**Check if attribute exists/is empty**:
```json
{
  "attributen": [
    {
      "uri": "https://loc.data.wegenenverkeer.be/ns/implementatieelement#Locatie.puntlocatie>adres>straat",
      "isLeeg": true
    },
    {
      "uri": "https://loc.data.wegenenverkeer.be/ns/implementatieelement#Locatie.puntlocatie>adres>gemeente",
      "isLeeg": false
    }
  ]
}
```

### 2. Filter op betrokkene relaties (Involved Party Relations)

Filter on `heeftBetrokkene` relations. Both `rol` and `aimId` can be arrays.

**Structure**:
```json
{
  "heeftBetrokkene": {
    "rol": "eigenaar",
    "aimId": ["3e62e590-89aa-4377-9497-d1ed0d7d351d", "756cd2c2-3071-4bd4-8dc7-d862497bd0f5"],
    "negatie": true
  }
}
```

**Check if no betrokkene exists**:
```json
{
  "heeftBetrokkene": {
    "isLeeg": true
  }
}
```

**Multiple betrokkene filters (AND)**:
```json
{
  "heeftBetrokkene": [
    {
      "aimId": ["216a247d-89e6-4e2a-bbfc-5a60bed93e65-cHV5ybDpBZ2VudA"],
      "rol": ["toezichter"]
    },
    {
      "aimId": ["35de1da1-8ef3-45bf-bf91-cdb23e0889cc-cHV5ybDpBZ2VudA"],
      "rol": ["toezichtsgroep"],
      "negatie": true
    }
  ]
}
```

### 3. Filter op assetrelaties (Asset Relations) - *For assetrelaties endpoint only*

See assetrelaties section below.

### 4. Filter op gekoppelde bestekken (Contract Links)

**Structure** (only single filter, no arrays of filters):
```json
{
  "bestekKoppeling": {
    "status": ["actief", "toekomstig"],
    "awvId": [
      "e88fb774-2a74-440d-aa4f-1aa796fd488d-YnM6aW1wbGVtZW50YXRpZWVsZW1lbnQjRHRjQmVzdGVra29wcGVsaW5nLmJlc3Rla0F3dklk",
      "29ee1a5f-7e9b-4796-97c6-9b939413111d-YnM6aW1wbGVtZW50YXRpZWVsZW1lbnQjRHRjQmVzdGVra29wcGVsaW5nLmJlc3Rla0F3dklk"
    ]
  }
}
```

**Assets without bestek koppeling**:
```json
{
  "bestekKoppeling": {
    "isLeeg": true
  }
}
```

---

## Searching for Specific Asset Types (Simple & Fast)

**Use the top-level `typeUri` or `typeUuid` filter** - this is the recommended approach, much faster than nested `attributen`.

### Recommended: Filter by `typeUri` (Asset Type URI)

```python
# AI AGENT WRITES: Simple filter using top-level typeUri
filter = {
    "typeUri": "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom",
    "actief": "true"  # Optional: only active assets
}

assets = list(emson_client.get_assets_by_filter(filter, size=100))
```

### Recommended: Filter by `typeUuid` (Asset Type UUID)

```python
# Even faster - uses type UUID instead of URI
filter = {
    "typeUuid": "dc7f1b4e-7300-434f-a014-4353d274a67f",  # Example: WVLichtmast type UUID
    "actief": "true"
}

assets = list(emson_client.get_assets_by_filter(filter, size=100))
```

### Multiple Asset Types (OR logic)

```python
filter = {
    "typeUri": [
        "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom",
        "https://grp.data.wegenenverkeer.be/ns/installatie#IMKLManhole",
        "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Kast"
    ],
    "actief": "true"
}

assets = list(emson_client.get_assets_by_filter(filter, size=100))
```

### Combined with Other Simple Filters

```python
# Type + active + name pattern + spatial
filter = {
    "typeUri": "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom",
    "actief": "true",
    "naam": "21985",  # Partial name match
    # "intersect": "POLYGON (...)",  # Optional spatial filter
}

assets = list(emson_client.get_assets_by_filter(filter, size=50))
```

### Legacy: Nested `attributen` Filter (Still Works)

For complex attribute queries not covered by simple filters:

```python
# Only use when simple filters aren't sufficient
filter = {
    "attributen": [
        {
            "uri": "AIMObject.typeURI",
            "operator": "EQ",
            "waarde": "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom"
        }
    ]
}
```

---

## Common Asset Type URIs (Reference)

From the documentation examples:
| Asset Type | URI |
|------------|-----|
| IMKLManhole (Put) | `https://grp.data.wegenenverkeer.be/ns/installatie#IMKLManhole` |
| Kast (Cabinet) | `https://lgc.data.wegenenverkeer.be/ns/installatie#Kast` |
| RechteSteun (Pole) | `https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#RechteSteun` |
| IMKLPole | `https://grp.data.wegenenverkeer.be/ns/installatie#IMKLPole` |
| Voertuiglantaarn (Traffic Light) | `https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Voertuiglantaarn` |
| VLAN | `https://wegenenverkeer.data.vlaanderen.be/ns/installatie#VLAN` |
| UPSLegacy | `https://lgc.data.wegenenverkeer.be/ns/installatie#UPSLegacy` |
| Boom (Tree) | `https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom` |
| Voedingskabel (Power Cable) | `https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Voedingskabel` |
| IMKLActivityComplex | `https://grp.data.wegenenverkeer.be/ns/installatie#IMKLActivityComplex` |
| ProefBoomToestand (Tree Inspection) | `https://bz.data.wegenenverkeer.be/ns/beheeractie#ProefBoomToestand` |
| ProefBoomToestand (Controlefiche) | `https://bz.data.wegenenverkeer.be/ns/controlefiche#ProefBoomToestand` |
| Wegkantkast | `https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Wegkantkast` |
| Z30Paal | `https://lgc.data.wegenenverkeer.be/ns/installatie#Z30Paal` |
| IMKLAppurtenance | `https://grp.data.wegenenverkeer.be/ns/installatie#IMKLAppurtenance` |

---

## Assetrelatie Search (POST /api/otl/assetrelaties/search)

Implemented via `get_assetrelaties_by_filter()` and `get_resource_by_cursor("assetrelaties", ...)`.

### Filters for Assetrelaties

| Filter Key | Description | Example Value |
|------------|-------------|---------------|
| `asset` | Bron OF doel asset ID or AIMID | `"d0ae889f-b2b9-4aa0-be32-ce42c55552c6"` |
| `bronAsset` | Bron asset ID or AIMID | `"d0ae889f-b2b9-4aa0-be32-ce42c55552c6"` |
| `doelAsset` | Doel asset ID or AIMID | `"ad5c41d0-e332-4d0e-bf20-2d295dd521dc"` |
| `typeUri` | Relatie type URI | `"https://bz.data.wegenenverkeer.be/ns/onderdeel#HeeftBeheeractie"` |

**Example**:
```python
filter = {
    "typeUri": "https://bz.data.wegenenverkeer.be/ns/onderdeel#HeeftBeheeractie"
}
relaties = list(emson_client.get_assetrelaties_by_filter(filter, size=100))
```

---

## Usage Examples for AI Agents

### Initialize Client
```python
from API.auth.factory import AWVAppAuthenticator
from API.auth.enums import AuthType, Environment
from API.clients.emson import EMSONClient

# Option 1: Via authenticator (recommended)
auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE)
emson_client = EMSONClient(authenticator=auth)

# Option 2: Direct (uses default config discovery)
emson_client = EMSONClient(auth_type=AuthType.COOKIE, env=Environment.PRD)
```

### Search Assets by Type (Simple & Fast - RECOMMENDED)

```python
# AI AGENT WRITES: Use top-level typeUri filter (fastest)
def get_assets_by_type(emson_client, type_uri: str, page_size: int = 100, only_active: bool = True):
    filter = {
        "typeUri": type_uri,
    }
    if only_active:
        filter["actief"] = "true"
    return list(emson_client.get_assets_by_filter(filter, size=page_size))

# Usage
boom_assets = get_assets_by_type(
    emson_client,
    "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom"
)

# Or with typeUuid (even faster if you know the UUID)
def get_assets_by_type_uuid(emson_client, type_uuid: str, page_size: int = 100, only_active: bool = True):
    filter = {"typeUuid": type_uuid}
    if only_active:
        filter["actief"] = "true"
    return list(emson_client.get_assets_by_filter(filter, size=page_size))
```

### Search Assets with Multiple Simple Filters

```python
# AI AGENT WRITES: Combine simple top-level filters
filter = {
    "typeUri": "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Boom",
    "actief": "true",
    "naam": "21985",  # Partial name search
}
assets = list(emson_client.get_assets_by_filter(filter, size=50))
```

### Search Assets by Location (Street/City) - Requires Nested Filter

```python
# Location filters require the nested attributen format
filter = {
    "attributen": [
        {
            "uri": "https://loc.data.wegenenverkeer.be/ns/implementatieelement#Locatie.puntlocatie>adres>gemeente",
            "operator": "EQ",
            "waarde": "Antwerpen"
        }
    ]
}
assets = list(emson_client.get_assets_by_filter(filter, size=100))
```

### Search Assets with Betrokkene (Toezichter)
```python
filter = {
    "heeftBetrokkene": {
        "rol": "toezichter",
        "aimId": ["3e62e590-89aa-4377-9497-d1ed0d7d351d"]
    }
}
assets = list(emson_client.get_assets_by_filter(filter, size=100))
```

### Get Asset by UUID (Direct Lookup)
```python
asset = emson_client.get_asset_by_uuid("00001d2a-550f-4194-b8c7-bd11ae3116b1-b25kZXJkZWVsI0Jvb20")
```

### Get Assetrelaties by Type
```python
filter = {
    "typeUri": "https://bz.data.wegenenverkeer.be/ns/onderdeel#HeeftBeheeractie"
}
relaties = list(emson_client.get_assetrelaties_by_filter(filter, size=100))
```

### Low-Level Cursor Control (Manual Pagination)
```python
# AI AGENT WRITES: When you need manual cursor control
for cursor, items in emson_client.get_resource_by_cursor(
    resource="assets",
    page_size=50,
    filters={"attributen": [{"uri": "AIMObject.typeURI", "operator": "EQ", "waarde": "..."}]},
    order_by_property="AIMNaamObject.naam",
    order_by_direction="ASC"
):
    for item in items:
        process(item)
    if cursor is None:
        break
```

---

## Response Structure

Assets are returned in `@graph` array. Each asset has:

```json
{
  "@id": "https://data.awvvlaanderen.be/id/asset/...",
  "@type": "https://grp.data.wegenenverkeer.be/ns/installatie#IMKLManhole",
  "AIMObject.assetId": {
    "DtcIdentificator.identificator": "...",
    "DtcIdentificator.toegekendDoor": "AWV"
  },
  "AIMObject.typeURI": "https://grp.data.wegenenverkeer.be/ns/installatie#IMKLManhole",
  "AIMObject.notitie": "...",
  "AIMNaamObject.naam": "...",
  "AIMDBStatus.isActief": true,
  "AIMToestand.toestand": "https://wegenenverkeer.data.vlaanderen.be/id/concept/KlAIMToestand/in-gebruik",
  "geo:Geometrie.log": [...],
  "loc:Locatie.geometrie": "SRID=31370;POINT Z(...)",
  "bs:Bestek.bestekkoppeling": [...],
  "tz:Toezicht.toezichter": {...},
  "tz:Toezicht.toezichtgroep": {...}
}
```

---

## Error Handling

The client raises `ProcessLookupError` on non-200 responses:

```python
try:
    asset = emson_client.get_asset_by_uuid(uuid)
except ProcessLookupError as e:
    # e.args[0] contains: "EMSON request failed (404) for asset 'uuid': ..."
    handle_error(e)
```

---

## What's Implemented vs What AI Agent Must Write

| Feature | Status | Location |
|---------|--------|----------|
| Client initialization | ✅ Implemented | `EMSONClient.__init__()` |
| Authentication (JWT, Cert, Cookie) | ✅ Implemented | Via `RequesterFactory` |
| Connection test | ✅ Implemented | `test_connection()` |
| Get asset by UUID | ✅ Implemented | `get_asset_by_uuid()` |
| Get assetrelatie by UUID | ✅ Implemented | `get_assetrelatie_by_uuid()` |
| Cursor-based pagination | ✅ Implemented | `get_resource_by_cursor()` |
| High-level asset filter search | ✅ Implemented | `get_assets_by_filter()` |
| High-level assetrelatie filter search | ✅ Implemented | `get_assetrelaties_by_filter()` |
| **Simple top-level filters** (`typeUri`, `actief`, `typeUuid`, `uuid`, `naam`, `aimId`, `id`, `intersect`) | ✅ **API supports** | AI Agent constructs dict |
| **Nested `attributen` filters** (complex attribute queries) | ✅ **API supports** | AI Agent constructs dict |
| **Nested `heeftBetrokkene` filters** | ✅ **API supports** | AI Agent constructs dict |
| **Nested `bestekKoppeling` filters** | ✅ **API supports** | AI Agent constructs dict |
| Helper method `get_assets_by_type()` | ❌ Not implemented | Could be added |
| Type URI constants | ❌ Not implemented | Could be added |

---

## Adding a Helper Method (Suggestion)

To make asset type filtering easier, add to `EMSONClient`:

```python
# In emson.py - AI agent could add this method
def get_assets_by_type(
    self,
    type_uri: str | None = None,
    type_uuid: str | None = None,
    size: int = 100,
    order_by_property: str | None = None,
    only_active: bool = True,
    additional_filters: dict | None = None,
) -> Generator[dict[str, Any], None, None]:
    """Get assets filtered by type URI or UUID (uses simple top-level filters)."""
    if not type_uri and not type_uuid:
        raise ValueError("Either type_uri or type_uuid must be provided")
    
    filters = {}
    if type_uri:
        filters["typeUri"] = type_uri
    if type_uuid:
        filters["typeUuid"] = type_uuid
    if only_active:
        filters["actief"] = "true"
    if additional_filters:
        filters.update(additional_filters)
    
    yield from self.get_assets_by_filter(filters, size=size, order_by_property=order_by_property)
```

---

## References

- Official EMSON API Docs: https://apps.mow.vlaanderen.be/emson/docs/
- Swagger UI: https://apps.mow.vlaanderen.be/emson/swagger-ui/index.html
- Source: `API/clients/emson.py`
- Last updated: 2026-12-01 (per official docs)