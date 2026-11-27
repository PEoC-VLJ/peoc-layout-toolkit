"""Reassemble energy from exported potentials, independently of graph currents."""
from pathlib import Path
import json
import numpy as np
import pytest

ROOT=Path(__file__).resolve().parents[1]


def test_published_fields_conserve_energy_and_keep_exact_geometry_between_contacts():
    data=json.loads((ROOT/'docs/dev3_distributed_benchmarks.json').read_text())
    assert data['classification']=='constructed_numerical_validation_not_experimental'
    fingerprints={}
    for case in data['cases']:
        fingerprints.setdefault(case['shape'],set()).add(case['geometry_sha256'])
        last=case['fem'][-1];nodes=np.asarray(last['nodes_um']);triangles=np.asarray(last['triangles']);voltage=np.asarray(last['potential_v'])
        a,b,c=(nodes[triangles[:,i]] for i in range(3));v=voltage[triangles]
        twice=(b[:,0]-a[:,0])*(c[:,1]-a[:,1])-(b[:,1]-a[:,1])*(c[:,0]-a[:,0])
        gx=v[:,0]*(b[:,1]-c[:,1])+v[:,1]*(c[:,1]-a[:,1])+v[:,2]*(a[:,1]-b[:,1])
        gy=v[:,0]*(c[:,0]-b[:,0])+v[:,1]*(a[:,0]-c[:,0])+v[:,2]*(b[:,0]-a[:,0])
        assert np.all(twice>0)
        energy=np.sum((gx*gx+gy*gy)/(2*twice))/case['sheet_rho_ohm_sq']
        assert energy==pytest.approx(case['voltage_v']**2/last['resistance_ohm'],rel=1e-7)
        assert voltage.min()>-1e-7 and voltage.max()<1+1e-7
        assert case['last_fem_increment_relative']<.01
        assert all(r['kcl_relative_error']<1e-7 and r['power_relative_error']<1e-7 for r in case['fem'])
    assert set(fingerprints)=={'rectangle','trapezoid','triangle'}
    assert all(len(hashes)==1 for hashes in fingerprints.values())
