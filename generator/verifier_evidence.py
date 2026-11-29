"""Reviewed alternative disclosures keyed by document and filed fact, never by submission."""
def apply_evidence(truth, task_directory):
    """Update private provenance metadata. Numeric assumptions and gold stay fixed."""
    materials = task_directory/'environment/materials'
    for fact_id, fact in truth['facts'].items():
        document = fact['doc']
        if (document, fact_id, fact['line']) == ('MS24', 'cash', 3502):
            text = (materials/'MS24.txt').read_text().splitlines()
            assert 'totaled $75.5 billion' in text[3126] and text[3501] == 'L3502\t75,543'
            fact['equiv'] = sorted(set([*fact['equiv'], 3127]))
        if (document, fact_id, fact['line']) == ('DIS24', 'histprod', 9726):
            text = (materials/'DIS24.txt').read_text().splitlines()
            assert text[5881:5883] == ['L5882\tProduced content','L5883\t(10,454)']
            assert text[9725] == 'L9726\t10,454'
            fact['equiv'] = sorted(set([*fact['equiv'], 5883]))
        if (document, fact_id, fact['line']) == ('INT25', 'cash', 3893):
            text = (materials/'INT25.txt').read_text().splitlines()
            assert text[4809] == 'L4810\tCash and cash equivalents'
            assert text[4814] == 'L4815\tShort-term investments'
            assert text[4811] == 'L4812\t14,265' and text[4815] == 'L4816\t23,151'
            fact['components'] = [
                {'line':4812,'value':14265}, {'line':4816,'value':23151}
            ]
            assert sum(part['value'] for part in fact['components'])==fact['num']*fact['scale']
