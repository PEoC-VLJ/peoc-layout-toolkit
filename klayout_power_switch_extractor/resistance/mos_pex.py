"""Contracts for reviewed PDK LVS -> MOS association -> coupled SPICE solving.

No device is recognized from generic mask overlap here. No MOS equation or
VGS correction is implemented. PassiveExtractionResult remains MOS-free.
"""
from dataclasses import dataclass,field
from pathlib import Path
from typing import Protocol, Mapping
import hashlib
import math
import json


def network_fingerprint(network):
    data=dict(nodes=sorted(network.nodes),edges=sorted((a,b,g) for (a,b),g in network.edges.items()),
        source=network.source,drain=network.drain,geometry=network.provenance.get('geometry_sha256'),
        profile=network.provenance.get('profile_sha256'),mesh=network.provenance.get('mesh_size_um'),
        locations=getattr(network,'node_locations',{}))
    data['external_ports']=getattr(network,'external_ports',{})
    data['mesh_node_map']=getattr(network,'mesh_node_map',{})
    data['ideal_excitations']=network.provenance.get('ideal_excitations',{})
    data['bound_device_nodes']=network.provenance.get('bound_device_nodes',{})
    data['recognized_device_geometry']=[(d['device_id'],d['width_um'],d['length_um'],d['parameters']) for d in network.provenance.get('lvs_record',{}).get('devices',[])]
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class VerifiedArtifact:
    path: str
    sha256: str

    def verify(self):
        if hashlib.sha256(Path(self.path).read_bytes()).hexdigest()!=self.sha256:
            raise ValueError('PDK/model artifact SHA-256 mismatch: '+self.path)


@dataclass(frozen=True)
class MosTerminalAssociation:
    device_id: str
    model_key: str
    width_um: float
    length_um: float
    terminals: Mapping[str, tuple]  # G/S/D/B -> explicit passive node IDs
    geometry_sha256: str
    pdk_lvs_rule: VerifiedArtifact
    recognition_record: str  # LVS device ID / independently reviewable provenance
    network_sha256: str | None = None
    lvs_database_sha256: str | None = None
    geometry_parameters: Mapping[str,float] = field(default_factory=dict)

    def validate(self, network):
        self.pdk_lvs_rule.verify()
        if self.network_sha256 and self.network_sha256!=network_fingerprint(network):
            raise ValueError('Stale MOS association: mesh, electrode, node mapping or material changed')
        if not self.device_id or not self.model_key or not self.recognition_record:
            raise ValueError('Explicit PDK device identity, model and LVS recognition record required')
        if self.geometry_sha256!=network.provenance['geometry_sha256']:
            raise ValueError('Stale MOS association: geometry changed')
        if set(self.terminals)!={'G','S','D','B'}:
            raise ValueError('PDK LVS association must explicitly resolve G/S/D/B')
        for terminal,nodes in self.terminals.items():
            if not nodes or not set(nodes)<=network.nodes:
                raise ValueError('Unresolved MOS terminal '+terminal)
        if any(not math.isfinite(x) or x<=0 for x in (self.width_um,self.length_um)):
            raise ValueError('MOS dimensions must be finite positive micrometres')


@dataclass(frozen=True)
class CompactModelBundle:
    pdk_revision: str
    corner: str
    model_keys: tuple
    artifacts: tuple[VerifiedArtifact,...]  # cards, includes, Verilog-A/OSDI binary
    simulator: str
    simulator_version: str

    def verify(self):
        if not all((self.pdk_revision,self.corner,self.model_keys,self.artifacts,self.simulator,self.simulator_version)):
            raise ValueError('Pin PDK revision, corner, models, simulator/version and every model dependency')
        for artifact in self.artifacts: artifact.verify()


@dataclass(frozen=True)
class CoupledDCRequest:
    network: object
    devices: tuple[MosTerminalAssociation,...]
    models: CompactModelBundle
    terminal_biases_v: Mapping[int,float]
    temperature_c: float

    def validate(self):
        self.models.verify()
        if not self.devices: raise ValueError('No PDK-recognized MOS devices')
        for device in self.devices:
            device.validate(self.network)
            if device.model_key not in self.models.model_keys: raise ValueError('Unbound compact model')
        if not math.isfinite(self.temperature_c) or self.temperature_c<=-273.15:
            raise ValueError('Invalid device temperature')
        if not self.terminal_biases_v or not set(self.terminal_biases_v)<=self.network.nodes:
            raise ValueError('Biases must reference explicit network nodes')
        if not all(math.isfinite(v) for v in self.terminal_biases_v.values()): raise ValueError('Nonfinite bias')


class CoupledSpiceBackend(Protocol):
    """Future adapter must solve all local G/S/D/B voltages self-consistently.

    Return node voltages, four-terminal currents, convergence diagnostics,
    KCL and power balance, exact model/backend hashes and validation level.
    No adapter is shipped as an operational MOS solver in dev2.
    """
    def solve_dc(self, request: CoupledDCRequest): ...
