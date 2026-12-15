"""Adapted from roman_telem.MASTEngDBQuery, MIT, see LICENSE.txt.

Keep the upstream MAST request and ACS channel selection. Use public CSV only,
bounded reads, no token lookup and no pandas dependency.
"""

import csv
import io
from pathlib import Path

import requests

CHANNELS = Path(__file__).with_name("ACS_Attitude.txt").read_text().split()
EDB_URL = "https://mast.stsci.edu/edp/api/v0.1/mnemonics/spa/roman/data"


class MASTEngDBQuery:
    def query_mnemonic(self, mnemonic, start_time, end_time):
        if mnemonic not in CHANNELS:
            raise ValueError("Unknown attitude channel")
        params = {
            "mnemonic": mnemonic,
            "s_time": start_time.strftime("%Y-%m-%dT%H:%M:%S"),
            "e_time": end_time.strftime("%Y-%m-%dT%H:%M:%S"),
            "result_format": "csv",
        }
        with requests.get(
            EDB_URL, params=params, timeout=(5, 20), stream=True, allow_redirects=False
        ) as response:
            response.raise_for_status()
            data = response.raw.read(262145, decode_content=True)
            if response.status_code != 200 or len(data) > 262144:
                raise ValueError("Invalid telemetry response")
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        return [(row["ObsTime"], row["EUValue"]) for row in reader]
