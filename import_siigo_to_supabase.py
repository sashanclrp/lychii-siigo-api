"""
Script: import_siigo_to_supabase.py

Purpose: Import Siigo invoices from JSON file into Supabase PostgreSQL

Requirements:
    pip install supabase python-dotenv

Environment Variables:
    SUPABASE_URL        -> Your Supabase project URL
    SUPABASE_KEY        -> Your Supabase anon/service key
"""

import json
import os
import uuid
from typing import List, Dict, Any
from dotenv import load_dotenv

try:
    from supabase import create_client, Client
except ImportError:
    print("ERROR: supabase not installed. Run: pip install supabase")
    exit(1)

load_dotenv()


def get_supabase_client() -> Client:
    """Create and return a Supabase client."""
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")

    if not url or not key:
        raise RuntimeError(
            "Missing SUPABASE_URL or SUPABASE_KEY environment variables"
        )

    return create_client(url, key)


def import_invoice(supabase: Client, invoice_data: Dict[str, Any]) -> tuple[int, bool]:
    """
    Import a single invoice and its items into Supabase using upsert.

    Returns: (number of items imported, invoice_was_new)
    """
    items_imported = 0
    invoice_was_new = False

    try:
        # Extract invoice header data
        inv_id = invoice_data.get("id")
        inv_date = invoice_data.get("date")
        customer_id = invoice_data.get("customer", {}).get("identification")

        if not inv_id or not inv_date or not customer_id:
            print(f"⚠️  Skipping invoice {inv_id}: Missing required fields")
            return 0, False

        # Check if invoice already exists
        existing_inv = supabase.table("siigo_inv").select("siigo_inv_id").eq("siigo_inv_id", inv_id).execute()
        invoice_was_new = len(existing_inv.data) == 0

        # Insert/update invoice header
        invoice_record = {
            "siigo_inv_id": inv_id,
            "inv_date": inv_date,
            "customer_identification": customer_id,
            # Note: inv_total, inv_subtotal, inv_taxes will be calculated by trigger
        }

        # Upsert invoice (insert or update if exists)
        supabase.table("siigo_inv").upsert(
            invoice_record,
            on_conflict="siigo_inv_id"
        ).execute()

        # Process invoice items
        items = invoice_data.get("items", [])

        # Batch upsert items for better performance
        item_records = []

        for idx, item in enumerate(items):
            # Generate unique UUID for each item using invoice_id + item_index + item_code
            # This ensures uniqueness even if Siigo returns duplicate IDs
            item_code = item.get("code", "")
            original_item_id = item.get("id", "")

            # Create deterministic unique ID based on invoice, position, and code
            unique_key = f"{inv_id}:{idx}:{item_code}:{original_item_id}"
            item_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, unique_key))

            item_qty = item.get("quantity", 1.0)
            item_price = item.get("price", 0.0)
            item_desc = item.get("description", "")
            item_total = item.get("total", 0.0)

            # Extract taxes as JSONB
            taxes = item.get("taxes", [])

            # Prepare item record
            item_record = {
                "siigo_detail_id": item_id,
                "siigo_inv_id": inv_id,
                "item_code": item_code,
                "item_quantity": item_qty,
                "item_description": item_desc,
                "item_price": item_price,
                "item_taxes": taxes,
                "item_total": item_total
            }

            item_records.append(item_record)
            items_imported += 1

        # Batch upsert all items at once (more efficient)
        if item_records:
            supabase.table("siigo_details").upsert(
                item_records,
                on_conflict="siigo_detail_id"
            ).execute()

        return items_imported, invoice_was_new

    except Exception as e:
        print(f"❌ Error importing invoice {invoice_data.get('id')}: {e}")
        raise


def main():
    """Main import process."""
    json_file = "siigo_invoices_2025.json"

    # Load JSON data
    print(f"📖 Loading invoices from {json_file}...")
    with open(json_file, "r", encoding="utf-8") as f:
        invoices: List[Dict[str, Any]] = json.load(f)

    print(f"📊 Found {len(invoices)} invoices to import")

    # Connect to Supabase
    print("🔌 Connecting to Supabase...")
    supabase = get_supabase_client()

    # Import invoices
    total_invoices = 0
    new_invoices = 0
    updated_invoices = 0
    total_items = 0
    failed_invoices = []

    for idx, invoice in enumerate(invoices, 1):
        try:
            items_count, is_new = import_invoice(supabase, invoice)
            total_invoices += 1
            total_items += items_count

            if is_new:
                new_invoices += 1
            else:
                updated_invoices += 1

            if idx % 10 == 0:
                print(f"   Processed {idx}/{len(invoices)} invoices...")

        except Exception as e:
            failed_invoices.append({
                "index": idx,
                "id": invoice.get("id"),
                "error": str(e)
            })
            print(f"⚠️  Failed to import invoice {idx}: {e}")

    # Summary
    print("\n" + "="*70)
    print("✅ Import completed!")
    print(f"   Total Processed:       {total_invoices}/{len(invoices)}")
    print(f"   New Invoices:          {new_invoices}")
    print(f"   Updated Invoices:      {updated_invoices}")
    print(f"   Items Imported:        {total_items}")
    print(f"   Failed:                {len(failed_invoices)}")
    print("="*70)

    if failed_invoices:
        print("\n❌ Failed Invoices:")
        for failed in failed_invoices:
            print(f"   - Invoice #{failed['index']} (ID: {failed['id']}): {failed['error']}")

    # Verify totals
    print("\n🔍 Verifying data in Supabase...")
    try:
        # Get invoice totals
        inv_result = supabase.table("siigo_inv").select(
            "siigo_inv_id, inv_total, inv_subtotal, inv_taxes"
        ).execute()

        # Get detail count
        detail_result = supabase.table("siigo_details").select(
            "siigo_detail_id",
            count="exact"
        ).execute()

        invoice_count = len(inv_result.data)
        detail_count = detail_result.count if hasattr(detail_result, 'count') else len(detail_result.data)
        total_amount = sum(inv["inv_total"] or 0 for inv in inv_result.data)
        total_subtotal = sum(inv["inv_subtotal"] or 0 for inv in inv_result.data)
        total_taxes = sum(inv["inv_taxes"] or 0 for inv in inv_result.data)

        print(f"\n📈 Database Summary:")
        print(f"   Total Invoices in DB:  {invoice_count:>10,}")
        print(f"   Total Details in DB:   {detail_count:>10,}")
        print(f"   Total Amount:          ${total_amount:>15,.2f}")
        print(f"   Total Subtotal:        ${total_subtotal:>15,.2f}")
        print(f"   Total Taxes:           ${total_taxes:>15,.2f}")

        # Verify against JSON analysis
        print(f"\n🔬 Data Integrity Check:")
        print(f"   Expected Invoices:     {len(invoices):>10,}")
        print(f"   Actual Invoices:       {invoice_count:>10,}")
        print(f"   Match:                 {'✅ YES' if invoice_count == len(invoices) else '❌ NO'}")

    except Exception as e:
        print(f"⚠️  Could not verify totals: {e}")


if __name__ == "__main__":
    main()
