# Questions to try with Skylog

## Has Roman looked here?

Start with `survey_region(target="M51", radius_arcmin=1, filters=["F062","F213"])`. Check both center lists. Use `search_archive` for each band, adding `program=1089` to focus on one program. Record which exposures cover the center, which only overlap the cone and which have uncertain coverage. If the query succeeds with no matches, report the exact area, filters, program and check time. A broader search might find other visits.

For a cluster, compare F106 and F158 skycells within one arcminute of Abell 3128, ICRS 52.479167°, −52.580556°. Check coverage and overlap before comparing catalog counts. A blended galaxy can generate several detections.

## Is a feature worth another look?

1. Give the reviewer only the coordinates, exposure IDs, search area and question. View an unmarked stamp first. Record the visible structure, nearby bright sources and detector edges before overlaying any measurements.
2. Compare a second observation at the same sky position. Check filter, point spread function, depth, pointing and orientation. An apparent arc attached to a galaxy's other arms may be a spiral. A line locked to detector axes may be instrumental. A smooth arc can evade a peak-based screen.
3. Compare a control position of similar depth and crowding. Report how many fields, peaks or groups were examined, including empty, ambiguous and masked cases. Preserve results that weaken the hypothesis.

## Has anyone cataloged it?

Use suitable external tools if available. Skylog's `match_catalogs` works between Roman file sets. It does not search external archives.

- Check [SIMBAD](https://simbad.cds.unistra.fr/simbad/) for identifiers and object types, [NED](https://ned.ipac.caltech.edu/) for extragalactic associations and [Gaia](https://gea.esac.esa.int/archive/) for foreground stars. For a suspected lens, also check published lens catalogs in [VizieR](https://vizier.cds.unistra.fr/) and field-specific studies in [ADS](https://ui.adsabs.harvard.edu/).
- Search both the possible foreground object and each distinct feature. Record service, catalog or paper, release, query date, sky position, epoch, search radius and separations. Choose a radius using positional uncertainties and source extent. Account for proper motion and repeated aliases. Compare a smaller radius or shifted control positions in crowded fields.
- Identify the evidence behind each association. A nearby galaxy entry cannot establish what lies behind it. Distinguish a projected neighbor, a candidate and a system supported by consistent images, redshifts and a physical lens model. Report “no match in the catalogs checked” with coverage limits. If external checks were unavailable, say so.

## Is there spectroscopy?

Search the same cone with `optical_element="GRISM"` or `"PRISM"`. Compare `visit_id` and `pa_aperture`. Confirm trace coverage, contamination, wavelength calibration and repeatability across orientations with dedicated spectral analysis before interpreting a line. Archive metadata alone cannot determine a redshift.

## Can another agent repeat this?

Pass the query, exact IDs, verified hashes, calibration and limitations through the host. For a blind repeat, withhold interpretations until after measurement. If local study tools are enabled, use `science_status` with the cited run ID to check the record. Flag changed inputs and report missing controls before interpreting any disagreement.
