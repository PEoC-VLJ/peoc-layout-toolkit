"""Run in the KLayout Python macro editor after KLAYOUT_SMOKE_CHECK.py.

Creates only an in-memory layout. No user-layout edits, profiles or files.
"""
import sys
import klayout.db as db
from klayout_power_switch_extractor import __version__
from klayout_power_switch_extractor.geometry.mesh import MeshGenerator2D
from klayout_power_switch_extractor.resistance.physical_network import Electrode, extract_passive_resistance

print('PEoC', __version__, 'Python', sys.version)
p=db.Polygon(db.Box(0,0,10000,10000))
p.insert_hole(db.Box(4000,4000,6000,6000))
m=MeshGenerator2D.create_polygon_mesh(p,dbu=.001,max_edge_length=1,sheet_rho=1)
assert abs(m.provenance['area_um2']-96)<1e-8
ly=db.Layout();ly.dbu=.001;c=ly.create_cell('isolated_test')
c.shapes(ly.layer(1,0)).insert(db.Box(0,0,20000,10000))
s=Electrode('1/0',((0,0),(1,0),(1,10),(0,10)),'S')
d=Electrode('1/0',((19,0),(20,0),(20,10),(19,10)),'D')
r=extract_passive_resistance(ly,{'layers':{'1/0':2}},s,d,mesh_size_um=1)
assert abs(r.passive_resistance_ohm-3.6)<1e-6
assert r.kcl_relative_error<1e-6 and r.power_relative_error<1e-6
print('PASS: real in-memory polygons, hole area 96 um2, passive sheet 3.6 ohm, KCL/power balance.')
print('This does not validate Qt interaction, PDK material tables, MOS coupling or silicon prediction.')
