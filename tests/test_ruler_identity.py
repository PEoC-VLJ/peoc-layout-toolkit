from types import SimpleNamespace as NS
import pytest
from klayout_power_switch_extractor.geometry.ruler_contacts import choose_ruler,snapshot_rulers
from klayout_power_switch_extractor.geometry.contact_footprints import ContactFootprint


def ruler(identifier,x=0):
    return NS(id=identifier,points=[NS(x=x,y=0.),NS(x=x+1,y=1.)])


def test_multiple_rulers_need_identity_not_iteration_order():
    a,b=ruler(7),ruler(2,10)
    view=NS(each_annotation=lambda:iter([a,b]),each_annotation_selected=lambda:iter([]))
    with pytest.raises(ValueError,match='exactly one'):choose_ruler(view)
    assert choose_ruler(view,7).points_um==((0,0),(1,1))
    view.each_annotation=lambda:iter([b,a])
    assert choose_ruler(view,7).points_um==((0,0),(1,1))
    with pytest.raises(ValueError):choose_ruler(view,99)


def test_unique_selected_ruler_takes_precedence_and_ambiguous_selection_refuses():
    a,b=ruler(3),ruler(11,10)
    view=NS(each_annotation=lambda:iter([b,a]),each_annotation_selected=lambda:iter([a]))
    assert choose_ruler(view).annotation_id==3
    view.each_annotation_selected=lambda:iter([a,b])
    with pytest.raises(ValueError):choose_ruler(view)


def test_ruler_snapshot_copies_before_borrowed_wrapper_is_reused():
    annotation=ruler(1)
    def transient():
        yield annotation
        annotation.id=2;annotation.points[0].x=10;yield annotation
    snapshots=snapshot_rulers(NS(each_annotation=transient))
    assert snapshots[0].annotation_id==1 and snapshots[0].points_um[0]==(0,0)
    assert snapshots[1].annotation_id==2 and snapshots[1].points_um[0]==(10,0)


@pytest.mark.parametrize('width,height',[(0,1),(1,0),(0,0)])
def test_zero_area_two_point_rulers_are_refused(width,height):
    with pytest.raises(ValueError,match='positive dimensions'):
        ContactFootprint.rectangle('S',0,0,width,height)
