字体目录（随包分发，不装进系统字体目录）
========================================

取用时间：2026-12-14　　来源：googlefonts/noto-cjk（Google 官方 Noto 仓库）
仓库地址：https://github.com/googlefonts/noto-cjk
许可：SIL Open Font License 1.1（全文见同目录 OFL.txt）

----------------------------------------
1) NotoSansSC-Regular.otf
   名称：Noto Sans SC Regular
   版本：Version 2.004（nameID5: Version 2.004;hotconv 1.0.118;makeotfexe 2.5.65603）
   仓库内路径：Sans/SubsetOTF/SC/NotoSansSC-Regular.otf
   Git blob sha：fc0fda9394367c16c1af7555a2ae4d5e2e6a6f02
   字节：8,331,336
   SHA256：faa6c9df652116dde789d351359f3d7e5d2285a2b2a1f04a2d7244df706d5ea9
   字形数：31036（校验脚本：阶段4_2026-12-14/scripts/install_font.py）

2) NotoSerifSC-Regular.otf
   名称：Noto Serif SC Regular
   版本：Version 2.003（nameID5: Version 2.003;hotconv 1.1.1;makeotfexe 2.6.0）
   仓库内路径：Serif/SubsetOTF/SC/NotoSerifSC-Regular.otf
   Git blob sha：be55fbdf3fe53bfc99779389f3f0b875707bf496
   字节：11,625,800
   SHA256：e8f396decc1f0963a016a989c3d8852e863d1350996f573860a80767c83a1cd3
   字形数：31058（校验脚本：阶段4_2026-12-14/scripts/install_serif.py）

3) OFL.txt
   即 SIL Open Font License 1.1 全文，取自仓库 Sans/LICENSE
   字节：4,301
   SHA256：6a73f9541c2de74158c0e7cf6b0a58ef774f5a780bf191f2d7ec9cc53efe2bf2

----------------------------------------
为什么是「API 取 blob」而不是直接下载文件

2026-12-14 实测：raw.githubusercontent.com 与 cdn.jsdelivr.net 都连不上，
fonts.google.com 的打包下载超时；GitHub REST API（api.github.com）可达。
所以走 contents 接口列目录拿 blob sha，再 git/blobs/{sha} 取 base64 解码。
Google Fonts 的 CSS API 也能通，但它给的是按 unicode-range 切过的小子集（woff2），
不能直接当整套中文字体用，所以没有采用。

----------------------------------------
怎么用

代码默认就会找到这里（查找顺序：PC_FONT_<角色> > PC_FONT_DIR > 本目录 >
系统字体目录 > 用户字体目录）。中文角色 hei/yahei 指 NotoSansSC-Regular.otf，
song 指 NotoSerifSC-Regular.otf。

- 想临时换某个角色：set PC_FONT_HEI=D:/别的字体.otf
- 想整套换目录：set PC_FONT_DIR=D:/某个字体目录
- 拉丁角色（arial/times 等）仍先找系统字体，找不到才退到本目录的 Noto Sans SC。

授权注意：OFL 允许随软件分发与商用，但**改过名字的衍生字体不能沿用原名**；
本目录这两个文件是原样拷贝，未做任何修改。
