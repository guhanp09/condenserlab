# Assembly and fabrication guide — Rev 0

This is a representative engineering assembly and a generic low-voltage validation fixture. No physical build or fit inspection has occurred. The solid exports and drawings are dimensioned starting designs; release to fabrication requires measuring the selected fan/radiator mounting interfaces and checking local tolerances.

## Full-scale study assembly

1. Regenerate `cad --all`; inspect `geometry_checks.json`, the native FreeCAD assembly, the STEP file and `drawing.svg` for the selected variant. SI STL filenames end `_m.stl`; most slicers expect **mm**, so scale these by 1000 on import or use the STEP export. Do not silently print a metre-unit STL as mm.
2. Fold four enclosure side walls from 2 mm aluminum sheet to a 424 mm outer square; clear interior is 420 mm. The CAD shell is a fused manufacturing envelope. Seams, corner angles and removable side panels are fabrication details to finalize after selecting a process. Deburr edges. Add four base feet using the provided solids/holes.
3. Mount the 420 mm gross core envelope at x=40–80 mm. Fit compressible perimeter gaskets so inlet air cannot bypass the core. Keep retaining bars outside the gross flow opening; use external angles/fasteners. A purchased core's headers and tubing are not represented by the homogenized envelope.
4. Install the 2 mm support baffle immediately upstream of x=280 mm. Its circular cutout clears the **outer** printed inlet ring. Bond/clamp the ring's outside circumference to this support so the flow aperture remains the CAD inner bore. Verify the joint is sealed. The CFD treats this thin support's flow blockage as a zero-thickness annulus at x=280 mm.
5. Print the 3 mm radial-wall shroud in PETG/ASA or another material selected for measured temperature and process. Use axial segments, adequate perimeters and a sealed joint if the part exceeds the printer's build volume. The 367 mm combined entry requires a suitably large printer or segmented construction. Split joints must not protrude into the bore. The faceted lip is intentional and matches the CFD source profile.
6. Install the fan on the common 390 mm flange using the generic four Ø5 mm holes on a 240 mm square pitch, or an adapter measured to suit the purchased fan. The reference cylinder is the swept envelope, **not a manufactured fan**. Add a commercial finger guard on both reachable rotor sides. Support the motor and guard with brackets external to the flow path; characterize their obstruction before comparison with the idealized CFD.
7. Verify fan orientation, clearances and alignment with power disconnected. Nominal bore 304 mm minus swept diameter 300 mm gives 2 mm radial clearance. The proposed ±0.3 mm print and ±0.5 mm cut tolerances do not alone establish a safe operating tip gap: add actual rotor runout, mounting eccentricity and thermal growth. Keep at least 1 mm minimum static gap for this prototype assumption, then inspect at low speed with a guard before full speed.
8. Leak-check gaskets at low fan speed. Verify mechanical restraint, no loose fasteners, no rotor contact and stable current before collecting data. Reassemble every candidate with the same core, guard, fan, gaskets, voltage/speed and measurement duct.

## Low-voltage rig

Use the rig native CAD, STEP and drawing under `experiments/test_rig/cad/`. Enclosure 144×144×160 mm; clear core interface 140×140×30 mm; nominal fan 120 mm. The flange is 160 mm OD, extends 3 mm beyond the enclosure discharge, and the hole square is 105 mm. These are generic, not commercial mounting specifications. The CAD includes the airflow module and mounting feet; hoses, sensors, tank and pump are purchased/bench-mounted components shown in the sensor schematic, not fictitious pressure-rated CAD.

Use an open, vented water reservoir and short, securely clamped tubing suitable for at least 60°C. Use an isolated, fused 12/24 V supply for fan, pump and an optional low-power heater. Prefer a supervised external warm-water source for initial tests. A heater needs liquid coverage, a thermostat and an independent over-temperature cutout; it must never heat a closed vessel or run dry. Assumed target water temperature ≤50°C, independent cutoff ≤55°C; use gloves and a catch tray. Do not route water over power supplies or exposed terminals. No refrigerant, pressurized refrigerant circuit or mains-water heater fabrication is required.

## DFM / DFA assessment

| Design | Fabrication change | Relative complexity | Assembly implication |
|---|---|---:|---|
| A | Straight tube and common flange | 1 | Smallest print envelope; simplest inspection |
| B | Rounded entry, faceted axial profile | 2 | Verify lip surface and baffle seal |
| C | Converging cone | 2 | Larger entry and print envelope |
| D | Combined lip and cone | 3 | Largest entry; segmentation more likely |

All four use the same outlet mounting interface. A is the reference build when improvements are below numerical/model uncertainty. Do not select a complex print solely from a small unvalidated simulated gain. Proposed dimensional tolerances are starting assumptions; actual machine capability and coupon checks control fabrication release. Header geometry, guards, wiring restraint, corrosion and long-term material temperature behavior remain to be finalized with purchased parts.
