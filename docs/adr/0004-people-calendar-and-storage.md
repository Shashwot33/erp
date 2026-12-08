# 0004. People records, calendar conversion, and private files

**Status:** Accepted

People records use a tenant-scoped identity counter. The format is stored in the tenant's `id-person` setting. The starter format creates a distinct code by Gregorian year and running sequence. Keep the year and sequence in any replacement format. Existing codes retain their original values.

Person dates are Gregorian ISO dates. The conversion endpoint returns a Gregorian date and a Bikram Sambat representation using the pinned `nepali-datetime` data. The `display-calendar` tenant setting controls the date picker default and falls back to the academic calendar. The geographic seed follows the seven provinces and 77 districts described by [Nepal's national census](https://giwmscdntwo.gov.np/media/pdf_upload/V-Internal%20Migration%20in%20Nepal-Updated%20Final%20Web%20Version-26-03-25_jmoqspb.pdf#page=52). A person's district determines their province.

Files are private objects whose keys include the tenant ID. Django validates authorization and scan status before issuing a three-minute S3 signed link. The S3 upload endpoint and the public endpoint used for signatures may differ. The development scanner simulates a clean result. Production leaves files pending until a scanner is integrated.

## Dependencies

- `nepali-datetime` supplies the Bikram Sambat calendar table and conversion.
- `django-storages[s3]` supplies the S3 adapter used with MinIO and compatible providers.
- TanStack Query and Table manage paged data and rendering. React Hook Form, its Zod resolver, and Zod validate the person form.
