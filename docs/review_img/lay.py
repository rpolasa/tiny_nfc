import klayout.db as db, klayout.lay as lay, sys
gds, out, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
lv = lay.LayoutView()
lv.set_config("background-color", "#ffffff")
lv.set_config("grid-visible", "false")
lv.load_layout(gds, True)
lv.max_hier()
# sky130 layer colors (a subset)
L = {(64,20):("#7f7fff","nwell"),(65,20):("#4cff4c","diff"),(66,20):("#ff5c5c","poly"),(67,20):("#a040a0","li1"),
     (68,20):("#3c6eff","met1"),(69,20):("#ff00ff","met2"),(70,20):("#00c0c0","met3"),(71,20):("#c08000","met4"),
     (89,44):("#ffa000","capm"),(86,20):("#ffb0b0","res"), (64,16):("#7f7fff","nwell pin")}
lv.clear_layers()
for (ln,dt),(c,nm) in L.items():
    p = lay.LayerPropertiesNode(); p.source = f"{ln}/{dt}@1"; p.fill_color = int(c[1:],16); p.frame_color = int(c[1:],16)
    p.dither_pattern = 1 if ln in (68,69,70,71) else 0; p.transparent = False; p.width = 1; p.name = nm
    lv.insert_layer(lv.end_layers(), p)
lv.zoom_fit()
lv.save_image(out, w, h)
print("ok", out)
