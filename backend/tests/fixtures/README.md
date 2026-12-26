# Reviewed fixtures

`onet31_synthetic.json` was authored for parser tests, not extracted from O*NET. All titles, descriptions, values and software examples are synthetic, nonpersonal and deliberately tiny. IDs follow source syntax but are not claims of real occupations. Column names reflect the inspected O*NET 31.0 text release. This is not student data, a relevance-labelled dataset or evaluation evidence. Tests package these tables into temporary ZIPs and locally monkeypatch the expected checksum; the production CLI has no checksum-bypass switch.

`narrative.json` holds 306 example sentences for the check on text written by Gemini, with the evidence each one cites. The students are fictional. The evidence is public O*NET 31.0 text and reviewed resource titles, see [attribution](../../../docs/data.md#attribution). None of the sentences is real Gemini output. The file's first line explains its fields.
