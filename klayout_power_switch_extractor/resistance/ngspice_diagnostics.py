"""Model loading diagnostics are evidence, never discarded silently."""
import re


def classify_ngspice_output(stdout,stderr,*,active_types=('psp103va',),unused_types=('pspnqs103va',)):
    text=stdout+'\n'+stderr;messages=[]
    for match in re.finditer(r'Unknown model type\s+([^\s]+)[^\n]*',text,re.I):
        kind=match[1].strip('"\'').lower()
        if kind in active_types or kind not in unused_types:raise RuntimeError('Active or unclassified model failed loading: '+match[0])
        messages.append(dict(category='UNUSED_RF_NQS_DECLARATION',model_type=kind,message=match[0],
            justification='Pinned LV instances use QS psp103va with rfmode=0; no RF/NQS instance is exported'))
    if re.search(r'(?im)^\s*(error\b|fatal\b)|unable to find definition|simulation interrupted|circuit not parsed',text):
        raise RuntimeError('ngspice reported an explicit parser/model/solver error; inspect preserved logs')
    return dict(active_model_types=list(active_types),classified_model_warnings=messages,
        other_warning_lines=[s.strip() for s in text.splitlines() if 'warning' in s.lower() and 'model issue' not in s.lower()])
