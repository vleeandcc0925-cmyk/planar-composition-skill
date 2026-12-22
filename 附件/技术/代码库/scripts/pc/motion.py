"""父子组只继承平移。先合成世界位移，光栅层只重采样一次。"""
from math import cos, radians, sin, tau


def group_offsets(groups, w, h, t):
    result = {}
    visiting = set()

    def offset(name):
        if name in result:
            return result[name]
        if name in visiting:
            raise ValueError(f"运动组循环引用: {name}")
        if name not in groups:
            raise ValueError(f"未知运动组: {name}")
        visiting.add(name)
        spec = groups[name]
        dx, dy = offset(spec["parent"]) if "parent" in spec else (0.0, 0.0)
        dx += spec.get("vx", 0) * w * t
        dy += spec.get("vy", 0) * h * t
        if "orbit" in spec:
            o = spec["orbit"]
            period = o.get("period", 0)
            if not period:
                raise ValueError(f"运动组 {name} 需要非零公转周期 period")
            theta = radians(o.get("phase", 0)) + tau * t / period
            # 椭圆双半径均以画高为单位，与 op_ellipse 一致。
            dx += h * o["rx"] * cos(theta)
            dy += h * o["ry"] * sin(theta)
        visiting.remove(name)
        result[name] = (dx, dy)
        return dx, dy

    for key in groups:
        offset(key)
    return result


def layers_at(recipe, w, h, t):
    """缓存只存原始图层。名称相同的两层也必须各自绘制。"""
    offsets = group_offsets(recipe.get("motion_groups", {}), w, h, t)
    for index, layer in enumerate(recipe["layers"]):
        if "motion_group" in layer:
            name = layer["motion_group"]
            if name not in offsets:
                raise ValueError(f"图层 {index} 引用了未知运动组: {name}")
            delta = offsets[name]
        else:
            delta = (0, 0)
        if layer.get("t_in", 0.0) <= t:
            yield index, layer, delta
