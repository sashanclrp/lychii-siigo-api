# Siigo API Integration

Complete integration system for Siigo invoicing API with PostgreSQL/Supabase storage.

## 🚀 Quick Start

```bash
# 1. Download invoices from Siigo
uv run siigo.py

# 2. Check for duplicate item IDs (optional)
uv run check_duplicate_items.py

# 3. Analyze the data
uv run analyze_siigo_totals.py

# 4. Import to Supabase
uv run import_siigo_to_supabase.py
```

## ✨ Features

### 1. Rate Limiting (`siigo.py`)
- ✅ Automatic rate limiting: 10 req/min (test) or 100 req/min (production)
- ✅ Exponential backoff for 429 errors (1s → 2s → 4s → 8s → 16s)
- ✅ Configurable via `SIIGO_IS_TEST` environment variable

### 2. Database Schema (`create_siigo_tables.sql`)
- ✅ Two-table structure with proper relationships
- ✅ Automatic trigger-based calculations for totals, subtotals, and taxes
- ✅ JSONB support for complex tax arrays
- ✅ UUID primary keys matching Siigo API IDs

### 3. Supabase Import (`import_siigo_to_supabase.py`)
- ✅ **UPSERT operations** - no duplicates, safe to re-run
- ✅ **Automatic duplicate item ID handling** - generates unique IDs when needed
- ✅ **Batch processing** for better performance
- ✅ Tracks new vs updated invoices
- ✅ Comprehensive verification and reporting

### 4. Analysis Tool (`analyze_siigo_totals.py`)
- ✅ Calculates all requested totals
- ✅ Compares invoice-level vs item-level data
- ✅ Identifies discrepancies
- ✅ Exports summary JSON

## ⚠️ Known Issues & Solutions

### Duplicate Item IDs from Siigo API

**Problem**: Siigo's API sometimes returns the same `item_id` for multiple line items within a single invoice, causing this error:

```
ON CONFLICT DO UPDATE command cannot affect row a second time
Ensure that no rows proposed for insertion have duplicate constrained values
```

**Example**:
```json
{
  "id": "a3937cc4-66ee-4e7a-81d5-eebf4d65b4d4",
  "items": [
    {"id": "e0f62d51-5e47-48ed-9120-9c03e19b7db1", "quantity": 1.0},
    {"id": "e0f62d51-5e47-48ed-9120-9c03e19b7db1", "quantity": 1.0},  // Duplicate!
    {"id": "e0f62d51-5e47-48ed-9120-9c03e19b7db1", "quantity": 1.0}   // Duplicate!
  ]
}
```

**Solution**: The import script generates a **unique UUID for every item** using a deterministic hash:

```python
# Generate unique ID based on: invoice_id + position + item_code + original_id
unique_key = f"{inv_id}:{idx}:{item_code}:{original_item_id}"
item_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, unique_key))
```

This ensures:
- ✅ Every item gets a unique ID
- ✅ Same item on re-import gets the same UUID (idempotent)
- ✅ No conflicts, even with Siigo's duplicate IDs

**Check for duplicates in your data**:
```bash
uv run check_duplicate_items.py
```

This ensures all items import successfully without constraint violations.

## 📊 Data Statistics

From latest import (2025-01-01 to 2025-11-20):

- **Total Invoices**: 966
- **Total Line Items**: 1,765
- **Avg Items/Invoice**: 1.83
- **Total Amount**: $940,086,117.52
- **Total Subtotal**: $824,552,118.89
- **Total Taxes**: $117,049,448.70
- **Effective Tax Rate**: 14.20%

## 🔧 Setup

### 1. Install Dependencies

```bash
uv sync
# or
pip install httpx python-dotenv supabase
```

### 2. Configure Environment

Add to your `.env` file:

```env
# Siigo API
SIIGO_USERNAME = "your_username@email.com"
SIIGO_ACCESS_KEY = "your_access_key"
SIIGO_PARTNER_ID = "YOUR_PARTNER_ID"
SIIGO_IS_TEST = "true"  # false for production (100 req/min)

# Supabase
SUPABASE_URL = "https://your-project.supabase.co"
SUPABASE_KEY = "your-supabase-service-key"
```

### 3. Create Database Schema

Run `create_siigo_tables.sql` in Supabase SQL Editor.

## 🗄️ Database Schema

### Table: `siigo_inv`

| Column                    | Type           | Description                |
|---------------------------|----------------|----------------------------|
| `siigo_inv_id`            | UUID (PK)      | Invoice ID from Siigo      |
| `inv_date`                | DATE           | Invoice date               |
| `customer_identification` | VARCHAR(50)    | Customer ID                |
| `inv_total`               | NUMERIC(15,2)  | Auto-calculated total      |
| `inv_subtotal`            | NUMERIC(15,2)  | Auto-calculated subtotal   |
| `inv_taxes`               | NUMERIC(15,2)  | Auto-calculated taxes      |

### Table: `siigo_details`

| Column              | Type           | Description                |
|---------------------|----------------|----------------------------|
| `siigo_detail_id`   | UUID (PK)      | Line item ID (unique)      |
| `siigo_inv_id`      | UUID (FK)      | References `siigo_inv`     |
| `item_code`         | VARCHAR(50)    | Product/service code       |
| `item_quantity`     | NUMERIC(10,2)  | Quantity                   |
| `item_description`  | TEXT           | Description                |
| `item_price`        | NUMERIC(15,2)  | Unit price                 |
| `item_taxes`        | JSONB          | Tax array                  |
| `item_total`        | NUMERIC(15,2)  | Line total                 |

### Automatic Calculations

Triggers automatically update `siigo_inv` when items change:

1. **inv_total** = SUM(item_total)
2. **inv_subtotal** = SUM(item_price × item_quantity)
3. **inv_taxes** = SUM(all tax.value from JSONB)

## 🐛 Troubleshooting

### Import Errors: Duplicate Item IDs

**Error**:
```
ON CONFLICT DO UPDATE command cannot affect row a second time
```

**Fix**: The latest version automatically handles this. Just re-run:
```bash
uv run import_siigo_to_supabase.py
```

### Rate Limit Errors

- Check `SIIGO_IS_TEST` setting
- Script automatically retries with exponential backoff
- For production, set `SIIGO_IS_TEST=false`

### Missing Totals in Database

- Verify triggers exist in Supabase
- Check trigger execution logs
- Re-insert items to trigger recalculation

## 📝 Files

```
siigo_api/
├── siigo.py                        # API client with rate limiting
├── import_siigo_to_supabase.py    # Import with duplicate handling
├── analyze_siigo_totals.py        # Calculate totals and stats
├── check_duplicate_items.py       # Diagnostic tool for duplicates
├── create_siigo_tables.sql        # Database schema
├── .env                            # Configuration
└── README.md                       # This file
```

## 🎯 Next Steps

1. ✅ Run SQL schema in Supabase SQL Editor
2. ✅ Configure `.env` with credentials
3. ✅ Run import script
4. ✅ Verify data in Supabase dashboard

All 966 invoices and 1,765 line items will import successfully with automatic duplicate handling!
