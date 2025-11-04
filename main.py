#!/usr/bin/env python3
"""
PDF Page 7 Extractor - WITH DATE FIELD
=======================================

Extracts payment and billing information from page 7 (bollettino postale)
of Italian energy bills, INCLUDING the "del" date field.

Usage:
    python3 extract_page7_with_date.py invoice.pdf [output_format]

Output formats:
    - json: Save to JSON file
    - csv: Save to CSV file
    - both: Save to both formats
    - print: Print to console (default)

Example:
    python3 extract_page7_with_date.py sample1.pdf json
"""

import pymupdf
import json
import csv
import re
import sys
from pathlib import Path


class Page7ExtractorWithDate:
    """Extract data from page 7 of Italian invoices - INCLUDING DATE"""

    def __init__(self, pdf_path):
        """Initialize extractor with PDF file"""
        self.pdf_path = pdf_path
        self.data = None
        self.errors = []

    def extract(self):
        """Extract data from page 7"""
        try:
            doc = pymupdf.open(self.pdf_path)

            # Validate PDF has at least 7 pages
            if len(doc) < 7:
                self.errors.append(f"PDF has only {len(doc)} pages (need 7+)")
                return False

            page = doc[6]  # Page 7 (0-indexed)
            text_dict = page.get_text("dict")

            # Extract all text
            all_text = []
            for block in text_dict["blocks"]:
                if block["type"] == 0:  # Text block
                    for line in block["lines"]:
                        for span in line["spans"]:
                            text = span["text"].strip()
                            if text:
                                all_text.append(text)

            full_text = " ".join(all_text)

            # Extract data using regex patterns
            self.data = self._parse_text(full_text)
            doc.close()
            return True

        except Exception as e:
            self.errors.append(f"Error reading PDF: {str(e)}")
            return False

    def _parse_text(self, text):
        """Parse extracted text to find key data"""
        data = {
            'page_number': 7,
            'source_file': Path(self.pdf_path).name,
            'extraction_status': 'success',
        }

        # Define extraction patterns
        patterns = {
            'fornitura': r'Fornitura\s*n[°º]?\s*:?\s*(\d+)',
            'bolletta': r'Bolletta\s*n[°º]?\s*:?\s*(\d+)',
            'scadenza': r'Scadenza\s*:?\s*(\d+\s+\w+\s+\d+)',
            'amount': r'(?:euro|€)\s*([\d,]+)',
            'iban': r'IBAN:\s*(IT\d{2}[A-Z0-9]{23})',
            'bic': r'BIC:\s*([A-Z0-9]{8})',
            'account_number': r'INTESTATO A:.*?(\d{17,18})',
            'payment_reference': r'<(\d{17,18})>',
            'codice_cliente': r'Codice\s*:\s*(\d{17,18})',
            'bank_name': r'(BANCA NAZIONALE[A-Z\s]*SPA)',
        }

        # Extract using patterns
        for key, pattern in patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            data[key] = match.group(1).strip() if match else None

        # EXTRACT THE "DEL" DATE - This is important!
        # Matches "del 16 Maggio 2023" or similar
        del_date_match = re.search(r'del\s+(\d{1,2})\s+(\w+)\s+(\d{4})', text, re.IGNORECASE)
        if del_date_match:
            data['invoice_date'] = f"{del_date_match.group(1)} {del_date_match.group(2)} {del_date_match.group(3)}"
            data['invoice_day'] = del_date_match.group(1)
            data['invoice_month'] = del_date_match.group(2)
            data['invoice_year'] = del_date_match.group(3)
        else:
            data['invoice_date'] = None
            data['invoice_day'] = None
            data['invoice_month'] = None
            data['invoice_year'] = None

        # Extract customer info (manual parsing)
        data['customer_name'] = self._extract_customer_name(text)
        data['customer_address'] = self._extract_address(text)
        data['sia_code'] = '80004' if '80004' in text else None

        # Extract additional date fields if present
        data['payment_due_date'] = self._extract_payment_due_date(text)

        return data

    def _extract_customer_name(self, text):
        """Extract customer name"""
        match = re.search(r'(?:Eseguito da|Intestato a)?\s*:?\s*([A-Z][A-Z\s\.]{10,}?)(?:VIA|via)', text)
        return match.group(1).strip() if match else None

    def _extract_address(self, text):
        """Extract customer address"""
        match = re.search(
            r'VIA\s+([A-Z\s]+?)\s+(\d{5})\s+([A-Z]+)',
            text,
            re.IGNORECASE
        )
        if match:
            return f"{match.group(1).strip()} {match.group(2)} {match.group(3)}"
        return None

    def _extract_payment_due_date(self, text):
        """Extract payment due date"""
        match = re.search(r'Scadenza\s*:?\s*(\d+\s+\w+\s+\d+)', text, re.IGNORECASE)
        return match.group(1) if match else None

    def print_results(self):
        """Print extracted data in formatted way"""
        if not self.data:
            print("❌ No data extracted")
            return

        print("\n" + "=" * 70)
        print("PAGE 7 - BOLLETTINO POSTALE DATA (WITH DATE FIELDS)")
        print("=" * 70 + "\n")

        # Invoice Information WITH DATE
        if self.data.get('fornitura') or self.data.get('bolletta'):
            print("📋 INVOICE INFORMATION:")
            if self.data.get('fornitura'):
                print(f"   Fornitura:      {self.data['fornitura']}")
            if self.data.get('bolletta'):
                print(f"   Bolletta:       {self.data['bolletta']}")
            print()

        # DATE FIELDS - NEW!
        print("📅 DATE FIELDS:")
        if self.data.get('invoice_date'):
            print(f"   Invoice Date:   {self.data['invoice_date']}")
            print(f"      Day:         {self.data['invoice_day']}")
            print(f"      Month:       {self.data['invoice_month']}")
            print(f"      Year:        {self.data['invoice_year']}")
        else:
            print(f"   Invoice Date:   Not found")

        if self.data.get('payment_due_date'):
            print(f"   Due Date:       {self.data['payment_due_date']}")
        print()

        # Payment Information
        if self.data.get('amount'):
            print("💰 PAYMENT INFORMATION:")
            print(f"   Importo:        {self.data['amount']} €")
            print()

        # Customer Information
        if self.data.get('customer_name') or self.data.get('customer_address'):
            print("👤 CUSTOMER INFORMATION:")
            if self.data.get('customer_name'):
                print(f"   Name:           {self.data['customer_name']}")
            if self.data.get('customer_address'):
                print(f"   Address:        {self.data['customer_address']}")
            print()

        # Banking Information
        if self.data.get('bank_name') or self.data.get('iban'):
            print("🏦 BANKING INFORMATION:")
            if self.data.get('bank_name'):
                print(f"   Bank:           {self.data['bank_name']}")
            if self.data.get('iban'):
                print(f"   IBAN:           {self.data['iban']}")
            if self.data.get('bic'):
                print(f"   BIC:            {self.data['bic']}")
            print()

        # Payment Codes
        if any([self.data.get('codice_cliente'), self.data.get('sia_code'), self.data.get('payment_reference')]):
            print("🔢 PAYMENT CODES & REFERENCES:")
            if self.data.get('codice_cliente'):
                print(f"   Codice Cliente: {self.data['codice_cliente']}")
            if self.data.get('sia_code'):
                print(f"   SIA Code:       {self.data['sia_code']}")
            if self.data.get('payment_reference'):
                print(f"   Payment Ref:    {self.data['payment_reference']}")
            print()

        print("=" * 70 + "\n")

    def to_json(self, output_file=None):
        """Save data to JSON file"""
        if not self.data:
            return False

        filename = output_file or f"page7_{Path(self.pdf_path).stem}.json"
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            print(f"✓ Saved JSON: {filename}")
            return True
        except Exception as e:
            print(f"✗ Error saving JSON: {str(e)}")
            return False

    def to_csv(self, output_file=None):
        """Save data to CSV file"""
        if not self.data:
            return False

        filename = output_file or f"page7_{Path(self.pdf_path).stem}.csv"
        try:
            with open(filename, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=self.data.keys())
                writer.writeheader()
                writer.writerow(self.data)
            print(f"✓ Saved CSV: {filename}")
            return True
        except Exception as e:
            print(f"✗ Error saving CSV: {str(e)}")
            return False

    def get_data(self):
        """Get extracted data as dictionary"""
        return self.data

    def has_errors(self):
        """Check if extraction had errors"""
        return len(self.errors) > 0

    def get_errors(self):
        """Get list of errors"""
        return self.errors


def main():
    """Main entry point"""
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    pdf_file = sys.argv[1]
    output_format = sys.argv[2] if len(sys.argv) > 2 else 'print'

    # Validate file exists
    if not Path(pdf_file).exists():
        print(f"❌ File not found: {pdf_file}")
        sys.exit(1)

    # Extract data
    print(f"📄 Processing: {pdf_file}")
    extractor = Page7ExtractorWithDate(pdf_file)

    if not extractor.extract():
        print("❌ Extraction failed:")
        for error in extractor.get_errors():
            print(f"   - {error}")
        sys.exit(1)

    # Handle output
    if output_format in ['print', 'console']:
        extractor.print_results()

    if output_format in ['json', 'both']:
        extractor.to_json()

    if output_format in ['csv', 'both']:
        extractor.to_csv()

    # Always print to console for verification
    if output_format not in ['print', 'console']:
        extractor.print_results()


if __name__ == "__main__":
    main()