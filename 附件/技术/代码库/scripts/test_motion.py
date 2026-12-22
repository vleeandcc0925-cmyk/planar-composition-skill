"""python scripts/test_motion.py"""
import unittest
import numpy as np

from animate import render_frame
from compose import render_still
from pc.motion import group_offsets
from pc.ops_extra import op_roundrect, _shape_mask
from transition import is_static


class MotionTests(unittest.TestCase):
    def test_corner_radius(self):
        box = dict(x=.1, y=.1, w=.8, h=.8, color='#FFFFFF')
        # 在左上角向内 4px 处，10px 圆角覆盖该点，20px 圆角不覆盖。
        old = op_roundrect(100, 100, dict(box, r=.2))[:, :, 3]
        new = op_roundrect(100, 100, dict(box, radius_h=.2))[:, :, 3]
        mask = _shape_mask(100, 100, dict(box, type='roundrect', radius_h=[.2]*4))
        self.assertEqual(old[14, 14], 1)
        self.assertEqual(new[14, 14], 0)
        self.assertEqual(new[16, 16], 1)
        np.testing.assert_array_equal(mask, new)
        with self.assertRaises(ValueError):
            op_roundrect(100, 100, dict(box, r=.1, radius_h=.2))

    def test_inheritance(self):
        groups = {
            'tag': {'parent': 'moon', 'vx': 0.01},
            'moon': {'parent': 'planet', 'orbit': {'rx': .05, 'ry': .03, 'period': -4}},
            'planet': {'orbit': {'rx': .4, 'ry': .2, 'period': 4, 'phase': 90}}
        }
        offsets = group_offsets(groups, 200, 100, 1)
        np.testing.assert_allclose(offsets['planet'], [-40, 0], atol=1e-9)
        np.testing.assert_allclose(offsets['moon'], [-40, -3])
        np.testing.assert_allclose(offsets['tag'], [-38, -3])

    def test_bad_groups(self):
        for groups in [{'a': {'parent': 'b'}}, {'a': {'parent': 'b'}, 'b': {'parent': 'a'}},
                       {'a': {'orbit': {'period': 0}}}]:
            with self.assertRaises(ValueError):
                group_offsets(groups, 200, 100, 1)
        with self.assertRaises(ValueError):
            render_still(self.recipe('missing'))

    @staticmethod
    def recipe(name):
        return dict(canvas=dict(w=200, h=100), palette=dict(bg='#000000'),
                    motion_groups={'track': {'vx': .1}},
                    layers=[dict(op='circle', params=dict(cx=.2, cy=.5, r=.05, color='#FF0000')),
                            dict(op='circle', motion_group=name,
                                 params=dict(cx=.4, cy=.5, r=.05, color='#00FF00'))])

    def test_pixels_and_cache(self):
        recipe = self.recipe('track')
        self.assertFalse(is_static(recipe))
        cache = {}
        for t in (0, 1, 2, 0):
            img = render_frame(recipe, t, cache)
            np.testing.assert_array_equal(img, render_still(recipe, t))
            np.testing.assert_array_equal(img[50, 40], [255, 0, 0])
            np.testing.assert_array_equal(img[50, 80 + 20*t], [0, 255, 0])
            if t:
                self.assertEqual(img[50, 80].max(), 0)

    def test_independent_drift_and_start(self):
        recipe = self.recipe('track')
        recipe['layers'][1].update(t_in=1, drift={'vy': -.1})
        self.assertEqual(render_still(recipe, .5)[:, :, 1].max(), 0)
        self.assertEqual(render_still(recipe, 1)[40, 100, 1], 255)


if __name__ == '__main__':
    unittest.main()
