"""Qt-free orthographic field projection."""
import math

def project_point(x, y, z, yaw, elevation):
    """Orthographic azimuth + elevation projection in drawing units."""
    a, e = math.radians(yaw), math.radians(elevation)
    xx = x*math.cos(a)-y*math.sin(a)
    yy = (x*math.sin(a)+y*math.cos(a))*math.sin(e)-z*math.cos(e)
    depth = (x*math.sin(a)+y*math.cos(a))*math.cos(e)+z*math.sin(e)
    return xx, yy, depth

