# OpenBIM Interior Checker

**Check door clearances and furniture layouts in an IFC export.** OpenBIM Interior Checker runs locally and produces a searchable HTML report with plan details, dimensions and element IDs.

A cabinet can clear a closed door yet block it halfway through a swing. In the [sample model](demo.ifc), the cabinet sits 500 mm from a 900 mm door. The orange region shows where the two could meet. The dot marks one possible hinge position.

![Sample report showing the swing of a 900 mm door reaching a cabinet](preview.png)

**Version 0.3 · Early preview** · Created by Alina Shylenko, architect and interior designer.

## Try it without installing anything

Download [example.html](example.html) and open it in a browser. Choose **Doors** to compare the two possible hinge positions. Search for `Cabinet` to see which checks involve that element. The example uses a synthetic IFC4 model. One object intentionally has no geometry so you can see how the report handles skipped elements.

## Run a check

Use Python 3.12 in a fresh virtual environment. From the project directory, run the following commands.

```sh
python -m pip install -r requirements.txt
python checker.py demo.ifc 800 review.html
```

Open `review.html` in your browser. The second argument is the approach depth in millimetres. Choose a new output filename for each run. The sample should show one approach below 800 mm and two possible swings.

For a file picker, run `python checker.py` with Tk installed. On Windows x64, install Python 3.12 with the Python launcher and Tcl/Tk, extract the ZIP, then double-click `Start.cmd`. The launcher installs dependencies into a local environment on first use. The Windows launcher still needs testing on Windows.

## Read the report

| Check | What to look for |
| --- | --- |
| Approaches | Furniture within the chosen depth on either side of an opening |
| Niches | Openings that may be occupied by built-in wardrobes |
| Doors and cabinets | Possible swing conflicts, with alternative hinge positions |
| Heights | Selected diffusers and light fixtures close to their assigned storey level |
| Walls | Overlaps with furniture, fixtures or proxy elements in sampled sections |

Open **Elements and IFC GlobalIds** to trace each finding back to the model. In Revit, try **Select by ID** when the IFC tag matches the original element ID. A number preceded by `#` is local to the IFC file.

### Scope and limitations

- The tool reads one IFC file. Export doors, openings, furniture, walls and equipment together. It has been exercised on an IFC2X3 export from Revit and synthetic IFC4 cases.
- Clearance uses a linked opening when available and otherwise uses door geometry. The check assumes a vertical door with local X along its width. Intervening walls can cause false positives.
- A 90° sector estimates swing using the opening width. Confirm hinges, hardware and actual leaf dimensions on the drawings. Cabinet panels and niches depend on naming and geometry.
- Wall checks sample seven horizontal sections per candidate pair. Small intersections can escape detection. Intended recesses can also appear in the report.
- The 800 mm example is a user setting. Verify the design and applicable requirements independently.

## Privacy and feedback

The checker processes geometry on your computer. The HTML report contains project names, plan fragments and identifiers. Keep client files and reports private.

To report a false positive or a missed clash, open an issue with the IFC schema, exporter version, threshold, expected result and observed result. A minimal synthetic example helps reproduce the issue.

## Development

Run `python -m unittest -v` in the project directory. The suite includes an independent plan comparison with 1,000 generated rectangular prisms. The geometry pipeline uses IfcOpenShell, NumPy and Shapely.
