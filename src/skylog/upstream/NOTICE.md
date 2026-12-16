# Roman sources included in Skylog

- [JeffTools](https://github.com/RomanSpaceTelescope/JeffTools/blob/9ade63976b00ddbb4943c714419b9939fec5b5c6/src/RomanTools/telescope/instrument/filter/image_filter.py) supplies image_filter_params and both bandpass tables. Skylog adjusts package resource paths and formatting. See [the example notebook](https://github.com/RomanSpaceTelescope/JeffTools/blob/9ade63976b00ddbb4943c714419b9939fec5b5c6/notebooks/Example.ipynb) and [BSD-3-Clause license](jeff/LICENSE.txt).
- [roman-wfi-tools](https://github.com/RomanSpaceTelescope/roman-wfi-tools/tree/a27d6c722d5339b756406d270a7b73455e3eb495) supplies parse_visit_id from src/roman_mast.py and config/ACS_Attitude.txt. The adaptation of MASTEngDBQuery.query_mnemonic from src/roman_telem.py uses public CSV, fixed channels, timeouts and bounded reads. See [MIT license](wfi/LICENSE.txt).
- [Roman technical information](https://github.com/RomanSpaceTelescope/roman-technical-information/tree/14a9b0c98b0da723d0f2e4c6277956183c1fdd06/roman_technical_information/data/WideFieldInstrument/Imaging/EffectiveAreas) supplies CC0 v8 effective areas. Run scripts/filter_reference.py to rebuild the per-detector peaks and original file digests.

Skylog implements the attitude statistic and detector comparison. No upstream notebook executes on the server. When updating a pin, review upstream changes, update the packaged code or data and file hashes together, then rerun the instrument and comparison tests.

## WFI source catalog dictionary

[The source manifest](catalog_sources.json) records immutable file URLs and SHA-256 digests. The dictionary packages definitions and mask names. It never imports or runs the cited pipeline code.

- [romancal 0.20.2](https://github.com/spacetelescope/romancal/tree/9d7243573f659e058f997bc32150754c3540e128) and [1.2.0](https://github.com/spacetelescope/romancal/tree/61b45f1419b8ae5bc4a10f0482e0735d9308fa85) supply source catalog conventions, flag behavior and measurement details. Both use the same [BSD-3-Clause notice](romancal/LICENSE.txt).
- [roman_datamodels 1.2.0](https://github.com/spacetelescope/roman_datamodels/tree/a27a140afde05d285b43cdbac13f5d47959303a9) supplies pixel DQ names. [RAD 1.2.0](https://github.com/spacetelescope/rad/tree/e6c8650d98076c80ef13feea67828e42ecc80c02) supplies column metadata. Both carry this [BSD-3-Clause notice](roman_datamodels/LICENSE.txt).
- Photutils [2.3.0](https://github.com/astropy/photutils/blob/f060288dd9ece60c3ef11f5b7d45809ee845612d/LICENSE.rst) and [3.1.0](https://github.com/astropy/photutils/blob/f74721258a5dd9ad10a53dc58161158ada482dea/LICENSE.rst) are comparison sources for the ellipticity definition. A romancal version alone does not identify the installed dependency version.

Review release tags, schemas, actual producer code and license notices together when updating. Preserve discrepancies in the returned caveats. Use only public sources and keep verification offline at runtime.
