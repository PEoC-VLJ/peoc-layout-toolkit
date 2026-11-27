"""Conservative, reviewable PDK recognition for the two teaching PDKs.

Only confident recognition is used as a safety interlock; no auto-change of
selected technology and no implicit electrical device recognition.
"""

def identify_technology(found):
    layers = set(found)
    # Require three distinct canonical masks for a confident identification.
    if {'1/0', '5/0', '8/0'} <= layers:
        return 'IHP SG13G2'
    if {'22/0', '33/0', '34/0'} <= layers:
        return 'GF180MCU'
    if {'65/20', '66/20', '68/20'} <= layers:
        return 'SKY130'
    return None


def technology_mismatch(found, profile):
    detected = identify_technology(found)
    configured = str(profile.get('technology', '')).strip()
    if not detected or not configured:
        return None
    normalized = configured.lower().replace('-', '').replace(' ', '')
    expected = detected.lower().replace('-', '').replace(' ', '')
    if expected in normalized or normalized in expected:
        return None
    return ('TECHNOLOGY PROFILE MISMATCH: detected {} mask pattern, but selected "{}". '
            'In 2 · Technology choose the matching profile first. '
            'Do not interpret a mismatched 2.5D as physical geometry. '
            'The GF180-only transistor solver does not support IHP devices.'
            .format(detected, configured))


def assert_technology_match(found, profile):
    warning = technology_mismatch(found, profile)
    if warning:
        raise ValueError(warning)
