"""
Script: analyze_siigo_totals.py

Purpose: Analyze Siigo invoices JSON and calculate various totals
         Compares invoice-level totals vs. item-level calculations

Requirements:
    No external dependencies - uses only Python standard library
"""

import json
from typing import Dict, List, Any
from decimal import Decimal, ROUND_HALF_UP


def calculate_item_taxes_total(taxes: List[Dict[str, Any]]) -> Decimal:
    """Calculate total tax value from taxes array."""
    return sum(Decimal(str(tax.get("value", 0))) for tax in taxes)


def analyze_invoices(json_file: str = "siigo_invoices_2025.json"):
    """
    Analyze invoices and calculate totals in different ways.

    Calculations:
    1. Invoice-level totals (from invoice.total)
    2. Item-level totals (from item.total)
    3. Calculated subtotals (item.quantity * item.price)
    4. Calculated taxes (sum of item.taxes[].value)
    """

    # Load JSON data
    print(f"📖 Loading invoices from {json_file}...")
    with open(json_file, "r", encoding="utf-8") as f:
        invoices: List[Dict[str, Any]] = json.load(f)

    print(f"📊 Analyzing {len(invoices)} invoices...\n")

    # Initialize accumulators
    total_invoices = len(invoices)

    # Invoice-level totals (from API response)
    invoice_total_amount = Decimal("0")
    invoice_balance = Decimal("0")

    # Item-level totals (from items array)
    item_total_amount = Decimal("0")
    item_calculated_subtotal = Decimal("0")
    item_calculated_taxes = Decimal("0")

    # Detailed stats
    invoices_with_items = 0
    total_items = 0
    invoices_with_taxes = 0
    invoices_zero_total = 0

    # Discrepancy tracking
    discrepancies = []

    # Process each invoice
    for inv_idx, invoice in enumerate(invoices, 1):
        inv_id = invoice.get("id", "unknown")
        inv_date = invoice.get("date", "unknown")
        inv_number = invoice.get("name", "unknown")

        # Invoice-level data
        inv_total = Decimal(str(invoice.get("total", 0)))
        inv_balance = Decimal(str(invoice.get("balance", 0)))

        invoice_total_amount += inv_total
        invoice_balance += inv_balance

        # Process items
        items = invoice.get("items", [])

        if items:
            invoices_with_items += 1

        # Item-level calculations
        inv_item_total = Decimal("0")
        inv_item_subtotal = Decimal("0")
        inv_item_taxes = Decimal("0")

        for item in items:
            total_items += 1

            # Extract item data
            item_quantity = Decimal(str(item.get("quantity", 1)))
            item_price = Decimal(str(item.get("price", 0)))
            item_total = Decimal(str(item.get("total", 0)))
            item_taxes_array = item.get("taxes", [])

            # Calculate from item data
            inv_item_total += item_total
            inv_item_subtotal += (item_quantity * item_price)
            inv_item_taxes += calculate_item_taxes_total(item_taxes_array)

        # Accumulate totals
        item_total_amount += inv_item_total
        item_calculated_subtotal += inv_item_subtotal
        item_calculated_taxes += inv_item_taxes

        # Check for taxes
        if inv_item_taxes > 0:
            invoices_with_taxes += 1

        # Check for zero totals
        if inv_total == 0:
            invoices_zero_total += 1

        # Check for discrepancies
        discrepancy = abs(inv_total - inv_item_total)
        if discrepancy > Decimal("0.01"):  # More than 1 cent difference
            discrepancies.append({
                "invoice_id": inv_id,
                "invoice_number": inv_number,
                "date": inv_date,
                "invoice_total": float(inv_total),
                "calculated_total": float(inv_item_total),
                "difference": float(discrepancy)
            })

    # Calculate derived values
    calculated_total_from_items = item_calculated_subtotal + item_calculated_taxes

    # Print results
    print("=" * 70)
    print("📊 INVOICE ANALYSIS RESULTS")
    print("=" * 70)

    print("\n📈 BASIC STATISTICS")
    print("-" * 70)
    print(f"Total Invoices:                    {total_invoices:>15,}")
    print(f"Invoices with Items:               {invoices_with_items:>15,}")
    print(f"Invoices with Taxes:               {invoices_with_taxes:>15,}")
    print(f"Invoices with Zero Total:          {invoices_zero_total:>15,}")
    print(f"Total Line Items:                  {total_items:>15,}")
    print(f"Average Items per Invoice:         {total_items/total_invoices:>15.2f}")

    print("\n💰 INVOICE-LEVEL TOTALS (from API response)")
    print("-" * 70)
    print(f"Total Amount:                      ${invoice_total_amount:>15,.2f}")
    print(f"Total Balance (Unpaid):            ${invoice_balance:>15,.2f}")

    print("\n🧮 ITEM-LEVEL TOTALS (from items array)")
    print("-" * 70)
    print(f"Total Amount (sum item.total):     ${item_total_amount:>15,.2f}")
    print(f"Total Subtotal (qty × price):      ${item_calculated_subtotal:>15,.2f}")
    print(f"Total Taxes (sum taxes.value):     ${item_calculated_taxes:>15,.2f}")
    print(f"Calculated Total (subtotal + tax): ${calculated_total_from_items:>15,.2f}")

    print("\n🔍 COMPARISON & VALIDATION")
    print("-" * 70)
    difference = invoice_total_amount - item_total_amount
    print(f"Invoice Total vs Item Total Diff:  ${difference:>15,.2f}")

    subtotal_vs_total_diff = calculated_total_from_items - item_total_amount
    print(f"Calculated vs Item Total Diff:     ${subtotal_vs_total_diff:>15,.2f}")

    # Tax percentage analysis
    if item_calculated_subtotal > 0:
        effective_tax_rate = (item_calculated_taxes / item_calculated_subtotal) * 100
        print(f"Effective Tax Rate:                {effective_tax_rate:>15.2f}%")

    # Discrepancy report
    if discrepancies:
        print(f"\n⚠️  DISCREPANCIES FOUND: {len(discrepancies)} invoices")
        print("-" * 70)
        print("Top 10 discrepancies:")
        for disc in sorted(discrepancies, key=lambda x: abs(x["difference"]), reverse=True)[:10]:
            print(f"\n  Invoice: {disc['invoice_number']} ({disc['date']})")
            print(f"    ID: {disc['invoice_id']}")
            print(f"    Invoice Total:    ${disc['invoice_total']:>12,.2f}")
            print(f"    Calculated Total: ${disc['calculated_total']:>12,.2f}")
            print(f"    Difference:       ${disc['difference']:>12,.2f}")
    else:
        print("\n✅ NO DISCREPANCIES FOUND - All invoice totals match item totals!")

    print("\n" + "=" * 70)

    # Return summary for programmatic use
    return {
        "total_invoices": total_invoices,
        "invoice_total_amount": float(invoice_total_amount),
        "item_total_amount": float(item_total_amount),
        "item_calculated_subtotal": float(item_calculated_subtotal),
        "item_calculated_taxes": float(item_calculated_taxes),
        "calculated_total": float(calculated_total_from_items),
        "discrepancies_count": len(discrepancies),
        "total_items": total_items
    }


def export_summary_json(summary: Dict[str, Any], output_file: str = "siigo_analysis_summary.json"):
    """Export summary to JSON file."""
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"\n💾 Summary exported to {output_file}")


if __name__ == "__main__":
    summary = analyze_invoices()
    export_summary_json(summary)
