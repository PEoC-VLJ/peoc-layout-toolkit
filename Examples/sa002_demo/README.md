# SA-002 demonstration layout

`drain_bus_probes.gds` is `Examples/constructed_dev5/constructed_five_source_vias.gds`
(SG13G2 layer numbers) with three probe markers added. The source file is unchanged.

| Marker | Location | Bind to |
|---|---|---|
| 9000/0 (A) | Drain Metal2 pad, (-5.6, -0.8) to (-5.4, -0.6) um | Metal2 |
| 9001/0 (B) | Far end of the top drain finger, x 4.0 to 4.4 um | Metal1 |
| 9002/0 | Far end of a source finger (diagnostic case: path only through the transistor) | Metal1 |

The fixture is constructed and **not fabrication-ready** (SA-001, GDS_EXAMPLES.md).
The extracted value is the passive drain interconnect resistance from pad to finger
end with SG13G2 Rev. 1.2 target values; it is not a device R_on.
