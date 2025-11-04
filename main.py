#!/usr/bin/env python3
"""
FastAPI Application for PDF Page 7 Data Extraction
Simple version that runs without warnings
"""

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import pymupdf
import json
import csv
import re
from pathlib import Path
from datetime import datetime
import uvicorn

# Initialize FastAPI app
app = FastAPI(
    title="PDF Page 7 Extractor",
    description="Extract payment data from Italian postal slips",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create upload directory
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


class Page7Extractor:
    """Extract data from page 7 of Italian invoices"""

    def __init__(self, pdf_path):
        self.pdf_path = pdf_path
        self.data = None
        self.errors = []

    def extract(self):
        """Extract data from page 7"""
        try:
            doc = pymupdf.open(self.pdf_path)

            if len(doc) < 7:
                self.errors.append(f"PDF has only {len(doc)} pages (need 7+)")
                return False

            page = doc[6]
            text_dict = page.get_text("dict")

            all_text = []
            for block in text_dict["blocks"]:
                if block["type"] == 0:
                    for line in block["lines"]:
                        for span in line["spans"]:
                            text = span["text"].strip()
                            if text:
                                all_text.append(text)

            full_text = " ".join(all_text)
            self.data = self._parse_text(full_text)
            doc.close()
            return True

        except Exception as e:
            self.errors.append(f"Error reading PDF: {str(e)}")
            return False

    def _parse_text(self, text):
        """Parse extracted text"""
        data = {
            'page_number': 7,
            'source_file': Path(self.pdf_path).name,
            'extraction_status': 'success',
            'extraction_time': datetime.now().isoformat(),
        }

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

        for key, pattern in patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            data[key] = match.group(1).strip() if match else None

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

        data['customer_name'] = self._extract_customer_name(text)
        data['customer_address'] = self._extract_address(text)
        data['sia_code'] = '80004' if '80004' in text else None
        data['payment_due_date'] = self._extract_payment_due_date(text)

        return data

    def _extract_customer_name(self, text):
        match = re.search(r'(?:Eseguito da|Intestato a)?\s*:?\s*([A-Z][A-Z\s\.]{10,}?)(?:VIA|via)', text)
        return match.group(1).strip() if match else None

    def _extract_address(self, text):
        match = re.search(r'VIA\s+([A-Z\s]+?)\s+(\d{5})\s+([A-Z]+)', text, re.IGNORECASE)
        if match:
            return f"{match.group(1).strip()} {match.group(2)} {match.group(3)}"
        return None

    def _extract_payment_due_date(self, text):
        match = re.search(r'Scadenza\s*:?\s*(\d+\s+\w+\s+\d+)', text, re.IGNORECASE)
        return match.group(1) if match else None

    def get_data(self):
        return self.data

    def get_errors(self):
        return self.errors


# ============================================================================
# API ENDPOINTS
# ============================================================================

@app.get("/")
async def root():
    """Web interface"""
    try:
        return FileResponse("index.html")
    except:
        return {"message": "PDF Extractor API - Upload a PDF"}


@app.get("/api/health")
async def health_check():
    """Health check"""
    return {"status": "healthy", "service": "PDF Page 7 Extractor", "version": "1.0.0"}


@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload and extract PDF"""
    try:
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files allowed")

        file_path = UPLOAD_DIR / file.filename
        contents = await file.read()

        with open(file_path, 'wb') as f:
            f.write(contents)

        extractor = Page7Extractor(str(file_path))

        if not extractor.extract():
            raise HTTPException(status_code=400, detail=f"Extraction failed: {', '.join(extractor.get_errors())}")

        data = extractor.get_data()

        return {"success": True, "message": "PDF processed", "data": data}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/extract")
async def extract_json(file: UploadFile = File(...)):
    """Extract as JSON"""
    try:
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files allowed")

        file_path = UPLOAD_DIR / file.filename
        contents = await file.read()

        with open(file_path, 'wb') as f:
            f.write(contents)

        extractor = Page7Extractor(str(file_path))

        if not extractor.extract():
            return JSONResponse(status_code=400, content={"success": False, "errors": extractor.get_errors()})

        return {"success": True, "data": extractor.get_data()}

    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@app.post("/api/download-json")
async def download_json(file: UploadFile = File(...)):
    """Download as JSON"""
    try:
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files allowed")

        file_path = UPLOAD_DIR / file.filename
        contents = await file.read()

        with open(file_path, 'wb') as f:
            f.write(contents)

        extractor = Page7Extractor(str(file_path))

        if not extractor.extract():
            raise HTTPException(status_code=400, detail="Extraction failed")

        json_filename = f"extracted_{Path(file.filename).stem}.json"
        json_path = UPLOAD_DIR / json_filename

        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(extractor.get_data(), f, ensure_ascii=False, indent=2)

        return FileResponse(path=json_path, filename=json_filename, media_type="application/json")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/download-csv")
async def download_csv(file: UploadFile = File(...)):
    """Download as CSV"""
    try:
        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files allowed")

        file_path = UPLOAD_DIR / file.filename
        contents = await file.read()

        with open(file_path, 'wb') as f:
            f.write(contents)

        extractor = Page7Extractor(str(file_path))

        if not extractor.extract():
            raise HTTPException(status_code=400, detail="Extraction failed")

        csv_filename = f"extracted_{Path(file.filename).stem}.csv"
        csv_path = UPLOAD_DIR / csv_filename

        data = extractor.get_data()
        with open(csv_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=data.keys())
            writer.writeheader()
            writer.writerow(data)

        return FileResponse(path=csv_path, filename=csv_filename, media_type="text/csv")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("🚀 FastAPI PDF Extractor Server")
    print("=" * 70)
    print("\n📍 Starting server...")
    print("   URL: http://localhost:8000")
    print("   API Docs: http://localhost:8000/docs")
    print("\n✅ Press Ctrl+C to stop\n")

    # Run without reload=True to avoid the warning
    # reload=False is fine for local development
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=False)