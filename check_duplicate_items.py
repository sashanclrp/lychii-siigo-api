"""
Script: check_duplicate_items.py

Purpose: Identify invoices with duplicate item IDs in Siigo JSON data
"""

import json
from collections import Counter

def check_duplicates():
    """Check for duplicate item IDs within invoices."""

    with open("siigo_invoices_2025.json", "r", encoding="utf-8") as f:
        invoices = json.load(f)

    print(f"📊 Analyzing {len(invoices)} invoices for duplicate item IDs...\n")

    invoices_with_dupes = []
    total_duplicate_items = 0

    for inv in invoices:
        inv_id = inv.get("id", "unknown")
        inv_number = inv.get("name", "unknown")
        items = inv.get("items", [])

        if not items:
            continue

        # Count item IDs
        item_ids = [item.get("id") for item in items]
        id_counts = Counter(item_ids)

        # Find duplicates
        duplicates = {item_id: count for item_id, count in id_counts.items() if count > 1}

        if duplicates:
            invoices_with_dupes.append({
                "invoice_id": inv_id,
                "invoice_number": inv_number,
                "total_items": len(items),
                "unique_items": len(set(item_ids)),
                "duplicates": duplicates
            })
            total_duplicate_items += sum(count - 1 for count in duplicates.values())

    # Print results
    print("=" * 70)
    print("📋 DUPLICATE ITEM ID ANALYSIS")
    print("=" * 70)

    print(f"\nInvoices with duplicate item IDs: {len(invoices_with_dupes)}")
    print(f"Total duplicate items found: {total_duplicate_items}")

    if invoices_with_dupes:
        print(f"\n🔍 Sample invoices with duplicates (showing first 10):\n")

        for idx, inv in enumerate(invoices_with_dupes[:10], 1):
            print(f"{idx}. Invoice: {inv['invoice_number']}")
            print(f"   ID: {inv['invoice_id']}")
            print(f"   Total items: {inv['total_items']}")
            print(f"   Unique items: {inv['unique_items']}")
            print(f"   Duplicates: {inv['duplicates']}")
            print()

    print("=" * 70)
    print("\n💡 Solution: The import script now generates unique IDs for duplicate items")
    print("   using UUID5 based on: original_id + invoice_id + item_index")
    print("=" * 70)

if __name__ == "__main__":
    check_duplicates()
