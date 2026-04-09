"""
Financial Institution Transaction Extractor
============================================
Bank statement format (HDFC / CAMSfinserv style):
    Trxn ID | Value Date | Transaction Time | Mode | Narration | Type | Amount | Balance | Reference

Extracts ONLY the exact Narration of CREDIT transactions that match
known financial institution keywords OR auto-detected payday loan patterns.

Usage:
    python extract_fi_transactions.py                      # current folder
    python extract_fi_transactions.py /path/to/pdfs        # specific folder
    python extract_fi_transactions.py /path/to/pdfs -o out.txt
"""

import os
import re
import sys
import argparse
import pdfplumber
from pathlib import Path


# ─────────────────────────────────────────────────────────────────────────────
# KNOWN INSTITUTION KEYWORDS  (case-insensitive)
# ─────────────────────────────────────────────────────────────────────────────
INSTITUTIONS = [
    # Major NBFCs / HFCs
    "Bajaj Finserv", "Capital First", "Citicorp Finance",
    "Credila", "DHFL", "India Infoline Finance", "IIFL",
    "Indiabulls", "LIC Housing Finance", "Manappuram Finance",
    "Muthoot Finance", "PNB Housing", "Tata Capital",
    "Reliance Home Finance", "Shriram Housing Finance", "Sundaram Finance",
    "Hero Fincorp", "Aditya Birla", "Gromor",
    "JOHAL INVESTMENT", "KANIKA INVESTMENT", "DIGIKREDIT",
    "SMC", "MONEYWISE", "IDFC",
    "Niyogin", "CTEDELHOUS", "lendingkart",
    "DISBURSED", "DISBURSAL", "DISB",
    "Fintree", "EPIMONEY", "Home Credit",
    # Payday / NBFC
    "Kasar Credit", "Kangan Consultancy", "Unifinz", "Datta finance", "Woodland",
    "AGF Finlease", "DPAL", "Girdhar Finlease", "chinmay finlease", "Regency share",
    "Skyrise", "Agrim Fincap", "Richman Fincap", "Sunita finlease", "GSD trading",
    "Dev-AAshish Capitals", "RK Bansal", "Agarwal Assignments", "Goldline", "Chintamani",
    "Solomon Capital", "Kundan Finance", "Naman Finlease", "Sayyam investments", "Barwala Leasing",
    "Konark Commercial", "Dhanlaxmi", "TSB Finance", "Sawalasha", "Harshreejee Finserv",
    "Salora Capital", "Dhanrashi", "Devmuni", "Achiiver", "Tristar Fincon",
    "Gagan Metals", "Raghavi Finance", "Camero", "Digner finlease",
    "Neena Impex", "Goodskill Securities", "Sampati securities", "Navin bros",
    "Tycoon Finvest", "Amros Commercial", "U.Y fincorp", "Mahashakti finance",
    "UCA Finvest", "Ganesh Finlease", "Aman fincap", "Ayaan finserv",
    "Shashi Enterprises", "RKD Finance", "Pawantsut holdings", "Amar Amba finance",
    # Small Finance Banks
    "AU Small Finance Bank", "Capital Small Finance Bank", "ESAF Small Finance Bank",
    "Equitas Small Finance Bank", "Fincare Small Finance Bank", "Jana Small Finance Bank",
    "North East Small Finance Bank", "Suryoday Small Finance Bank", "Ujjivan Small Finance Bank",
    "Utkarsh Small Finance Bank",
    # General keywords
    "advance salary", "advancesalary", "advance sal",
    "early salary", "earlysalary",
    "loan",
]

_KW = re.compile(
    r"(" + "|".join(re.escape(k) for k in INSTITUTIONS) + r")",
    re.IGNORECASE,
)

# Auto-detect payday patterns
_PAYDAY = re.compile(
    r"\b("
    r"payday|pay\s*day|"
    r"instant\s*loan|quick\s*loan|personal\s*loan|pl\s*disburse|"
    r"loan\s*disburse|loan\s*credit|"
    r"salary\s*advance|advance.*salary|sal\s*adv|"
    r"early\s*salary|earlysalary|earnadvance|earned\s*wage|"
    r"cash\s*advance|cashadvance|"
    r"flexi\s*loan|flexiloan|flexi\s*credit|"
    r"emi\s*cr|line\s*of\s*credit|credit\s*line|"
    r"nbfc|fincorp|fincap|finlease|fintech|"
    r"moneytap|lazypay|nira\s*finance|kissht|kreditbee|moneyview|"
    r"prefr|paysen|faircent|loanfront|smartcoin|cashbean|mpokket|"
    r"freopay|fibe|slicepay|unipay|axio|zestmoney"
    r")\b",
    re.IGNORECASE,
)


def matches_keyword(text: str) -> bool:
    return bool(_KW.search(text)) or bool(_PAYDAY.search(text))


def clean_narration(raw: str) -> str:
    """Join multi-line narration into a single clean line."""
    return " ".join(raw.split())


def extract_from_pdf(pdf_path: str) -> list[str]:
    """
    Parse the PDF, find every CREDIT row whose Narration matches
    our keywords, and return the list of clean narration strings.
    """
    narrations = []
    seen = set()

    # Column indices for this statement format:
    # 0=TrxnID, 1=ValueDate, 2=TxnTime, 3=Mode, 4=Narration, 5=Type, 6=Amount, 7=Balance, 8=Reference
    NARRATION_COL = 4
    TYPE_COL      = 5

    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if not row or len(row) <= TYPE_COL:
                            continue

                        txn_type  = (row[TYPE_COL] or "").strip().upper()
                        narration = (row[NARRATION_COL] or "").strip()

                        # Only CREDIT rows
                        if txn_type != "CREDIT":
                            continue

                        # Skip header rows
                        if narration.lower() in ("narration", "description", "particulars", ""):
                            continue

                        clean = clean_narration(narration)

                        if not clean or clean in seen:
                            continue

                        if matches_keyword(clean):
                            seen.add(clean)
                            narrations.append(clean)

    except Exception as e:
        print(f"  [ERROR] {pdf_path}: {e}", file=sys.stderr)

    return narrations


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Extract credit transaction narrations from bank statement PDFs."
    )
    parser.add_argument("folder", nargs="?", default=".",
                        help="Folder with PDFs (default: current directory)")
    parser.add_argument("--output", "-o", default=None,
                        help="Save output to a text file")
    args = parser.parse_args()

    folder = os.path.expanduser(args.folder)
    if not os.path.isdir(folder):
        print(f"Error: '{folder}' is not a valid directory.")
        sys.exit(1)

    pdf_files = sorted(Path(folder).glob("*.pdf"))
    if not pdf_files:
        print(f"No PDF files found in: {folder}")
        sys.exit(0)

    blocks = []
    for pdf_path in pdf_files:
        narrations = extract_from_pdf(str(pdf_path))
        block = []
        block.append("=" * 60)
        block.append(pdf_path.name)
        block.append("=" * 60)
        if narrations:
            block.extend(narrations)
        else:
            block.append("No matching credit transactions found.")
        blocks.append("\n".join(block))

    final = "\n\n".join(blocks)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(final)
        print(f"Saved to: {args.output}")
    else:
        print(final)


if __name__ == "__main__":
    main()