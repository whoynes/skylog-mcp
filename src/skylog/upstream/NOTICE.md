# Roman reference data

Skylog reads the WFI imaging filter names from [peak_area.json](peak_area.json).
The table records the peak effective area and source file SHA-256 for each of
18 detectors. It derives from the [Roman technical information v8 effective areas](https://github.com/RomanSpaceTelescope/roman-technical-information/tree/14a9b0c98b0da723d0f2e4c6277956183c1fdd06/roman_technical_information/data/WideFieldInstrument/Imaging/EffectiveAreas)
(CC0). To rebuild it, run `uv run --locked python scripts/filter_reference.py`
from the source checkout. This downloads the pinned reference files.

## Historical sources

Earlier versions adapted [JeffTools](https://github.com/RomanSpaceTelescope/JeffTools/tree/9ade63976b00ddbb4943c714419b9939fec5b5c6)
([BSD-3-Clause](jeff/LICENSE.txt)) and [roman-wfi-tools](https://github.com/RomanSpaceTelescope/roman-wfi-tools/tree/a27d6c722d5339b756406d270a7b73455e3eb495)
([MIT](wfi/LICENSE.txt)) for instrument and telemetry checks. These digests
identify the original files at those revisions.

| Repository | Path | SHA-256 |
| --- | --- | --- |
| JeffTools | `src/RomanTools/data/F184_us220240305_bandpasses.txt` | `19caa31dfaa4503f0a518ceab886e7fa4f72da167052d8c611f36b5c487ef433` |
| JeffTools | `src/RomanTools/data/skinny_us220240305_bandpasses.txt` | `bfc8cb72edc12e031817245e952e26ea5e61d1965297c9a793eaee397020bc13` |
| JeffTools | `src/RomanTools/telescope/instrument/filter/image_filter.py` | `b21510af0d22d485c8ae47583abae4b0ab1f618bc32903b8fa8f62fd114ce0ce` |
| JeffTools | `notebooks/Example.ipynb` | `caa03c7906f13296f6f931ae2788a919a113fad744acf99bfc3519c87adf3a59` |
| roman-wfi-tools | `src/roman_mast.py` | `28f86df953b1f0e3f63edfc2995cff6bddfb9fd0fbc06fe4bf93fcf95c196ebd` |
| roman-wfi-tools | `src/roman_telem.py` | `eb91b2734922f4dfec58d40f9c7a96ed5898e123a1fe312ce0aa24d4fdb2d930` |
| roman-wfi-tools | `config/ACS_Attitude.txt` | `e7235d7465a43ba0f4ff8a1662b69aa5c1d4e3fa3eaafe7260f417306cc40800` |
