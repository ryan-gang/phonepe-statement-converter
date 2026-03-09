"""Convert copied PhonePe statement text files into pipe-separated records.

Input
1. Download your PhonePe statement PDF.
2. Copy all text from the PDF and paste it into one or more `.txt` files.

Usage
    python {0} PhonePe_Text_File_1.txt PhonePe_Text_File_2.txt
    python {0} *.txt

Output
For each input file, this script writes:
1. `<name>.psv` with columns:
   ts|payee|txn_id|utr_no|metadata|payer|kind|currency|amount
2. `<name>.ledger` with simple ledger entries for selected debits.

Notes
1. Records are accumulated in memory before writing output.
2. The parser tolerates common statement noise (headers, null bytes, month variants).
"""

import re
import traceback
import logging
import datetime
import sys
import glob
from dataclasses import dataclass, field, fields
from typing import List

START_OF_RECORD_MARKER = re.compile(
    r"^[A-Z][a-z][a-z]\s\d{2},\s20\d{2}$"
)
AMOUNT_MARKER = re.compile(r"[\d]+\.[\d]{2}$")
EXCLUDED = [
    r"Page \d* of \d*",
    r"This is a system generated statement.*",
    r"Date Transaction Details Type Amount",
]
REPLACE = {
    r"\x00": "",
    "₹": "",
    "Sept": "Sep",
}

@dataclass
class PhonePeTxn:
    """A record from the statement"""

    ts: datetime.datetime = field(default_factory=datetime.datetime.now)
    payee: str = ""
    txn_id: str = ""
    utr_no: str = ""
    metadata: str = ""
    payer: str = ""
    kind: str = ""
    currency: str = ""
    amount: float = 0.0

    @staticmethod
    def header(sep: str = "|") -> str:
        return sep.join([field.name for field in fields(PhonePeTxn)])

    def to_list(self) -> List[str]:
        return [
            self.ts.isoformat(),
            self.payee,
            self.txn_id,
            self.utr_no,
            self.metadata,
            self.payer,
            self.kind,
            self.currency,
            "%.02f" % self.amount,
        ]

    def to_xsv(self, sep: str = "|") -> str:
        """Note - doesn't handle escaping separator"""
        return sep.join(self.to_list())
    
    def to_ledger(self) -> str:
        if self.kind == "DEBIT" and "UPI Lite" in self.payer:
            return f'{self.ts.date()} ! "{self.payee}"; {self.metadata}\n    Expenses:Unknown           {self.amount:.02f} INR\n    Assets:Checking:PhonePe  \n'
        else:
            return ""

def clean_file(file_name: str, logger: logging.Logger):
    backup_file = file_name + ".bak"
    with open(file_name, "r") as f:
        data = f.readlines()
    with open(backup_file, "w") as f:
        f.write("".join(data))

    out_data: list[str] = []
    for line in data:
        for pattern, replacement in REPLACE.items():
            line = re.sub(pattern, replacement, line)
        line = re.sub(r"(\d),(\d)", r"\1\2", line)
        clean = line.strip()

        if any(re.match(excluded, clean) for excluded in EXCLUDED):
            logger.debug(f"Excluding line: {clean}")
            continue
        
        out_data.append(clean)

    with open(file_name, "w") as f:
        f.write("\n".join(out_data))

def build_record(r: list[str]) -> PhonePeTxn:
    # chop the record at last amount field after 7th
    len_r = len(r)
    for i in range(6, len_r):
        if AMOUNT_MARKER.search(r[i]):
            r = r[: i + 1]
            break
    len_r = len(r)
    nr = PhonePeTxn()
    nr.ts = datetime.datetime.strptime(r[0] + " " + r[1], "%b %d, %Y %I:%M %p")
    nr.payee = " ".join(r[2].split()[2:]).replace("- ", "").strip()
    nr.txn_id = r[3].split()[-1]
    try:
        if len_r == 8:
            nr.utr_no = r[4].split()[-1]
            nr.metadata = r[5]
            nr.payer = r[6]
            nr.kind = r[7].split()[0]
            nr.amount = float(r[7].split()[1])
        elif len_r == 7:
            nr.utr_no = r[4].split()[-1]
            nr.payer = r[5]
            nr.kind = r[6].split()[0]
            nr.amount = float(r[6].split()[-1])
        elif len_r == 6:
            nr.metadata = r[4]
            nr.kind = r[5].split()[0]
            nr.amount = float(r[5].split()[-1])
        else:
            raise Exception("Unexpected record format with %d lines: %s" % (len_r, r))
    except Exception as e:
        logging.error(traceback.format_exc())
        logger.error(r, len(r))
        logger.error(e)
    return nr


if __name__ == "__main__":
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) == 1:
        print(__doc__.format(sys.argv[0])) # type: ignore
        sys.exit(1)

    infiles = [f for l in sys.argv[1:] for f in glob.glob(l)]

    for infile in infiles:
        out_file = infile.replace(".txt", ".psv")
        ledger_file = infile.replace(".txt", ".ledger")
        page_num = 0
        record_number = 0
        records: List[PhonePeTxn] = []

        clean_file(infile, logger)

        with open(infile, "r") as f:
            line = f.readline()
            rec = []
            while line:
                l = line.strip()
                if START_OF_RECORD_MARKER.search(l):
                    if record_number > 0:
                        rec = build_record(rec)
                        records.append(rec)
                        logger.debug(rec.to_xsv())
                        logger.debug("</RECORD %d>" % (record_number))
                        rec = []
                    rec = [l]
                    record_number += 1
                    logger.debug("<RECORD %d>" % (record_number))
                else:
                    lr = len(rec)
                    if lr >= 1:
                        rec.append(l)
                line = f.readline()
            rec = build_record(rec)
            records.append(rec)
            records = records[::-1]

            logger.debug(rec.to_xsv())
            logger.debug("</RECORD %d>" % (record_number))

        with open(out_file, "w") as fo:
            fo.write(PhonePeTxn.header(sep="|") + "\n")
            for rec in records:
                fo.write(rec.to_xsv(sep="|") + "\n")
        logger.info("Created %s with %d records" % (out_file, record_number))
        
        with open(ledger_file, "w") as fo:
            for rec in records:
                ledger_entry = rec.to_ledger()
                if ledger_entry:
                    fo.write(ledger_entry + "\n")
        logger.info("Created %s with %d records" % (ledger_file, record_number))
