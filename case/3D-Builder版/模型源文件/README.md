# 外壳模型源文件

Claude 3D Builds 的参数化模型文件（Partdown 格式，单位 mm，Z 轴向上）。

| 文件 | 零件 |
|---|---|
| `main.asm.txt` | 总装配 |
| `front_frame.part.txt` | 前框，外壳共用的尺寸也在这里 |
| `clamp_right.part.txt` | 宽压条（从背面看在左边，USB 侧） |
| `clamp_left.part.txt` | 窄压条（从背面看在右边） |
| `back_cover.part.txt` | 后盖 |
| `foot.part.txt` | 桌面底座 |
| `fan_stack.part.txt` | 散热器和风扇的占位模型，风扇长宽是假设的 40 × 40 mm |
| `foam_pad`、`rubber_pad`、`insert_m3`、`nut_quarter`、`screw_*` | 外购件 |
| `*.test.txt` | 受力估算的设置，不包括结果 |
| `build_it.tab.txt`、`try_it.tab.txt` | 装配步骤和使用场景 |

**缺两个文件：** `q6a.step`（开发板）和 `screen7.step`（7 寸屏）是厂家的 CAD 模型，没有放进仓库。要重新生成整机，先到 Radxa 和微雪的资料页下载，再按这两个名字放进来。

## 常改的参数

| 参数 | 文件 | 现在的值 |
|---|---|---|
| 热熔螺母孔径 | `front_frame.part.txt`，`insert_hole_d` | 4.6 mm |
| USB 缺口上沿 | `front_frame.part.txt`，`port_z` | 28 mm |
| 1/4 螺母槽高 | `back_cover.part.txt`，`nut_h` | 5.8 mm |
| 屏幕后仰角 | `foot.part.txt`，`tilt` | 18° |

改了参数以后，要重新导出 `打印文件/` 里对应的 3MF，不然两边会不一致。
