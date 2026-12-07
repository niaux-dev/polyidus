//! Polyidus spike: Mneme item -> own layout -> SVG -> PNG (resvg) + PDF (svg2pdf).
use serde_json::Value;
use std::fmt::Write;

struct Style {
    name: &'static str,
    font: &'static str,
    ink: &'static str,
    grid: bool,
    ticks_in: bool,
    mirror: bool,
    minor: bool,
    palette: &'static [&'static str],
    frame_w: f64,
}

const DAEDALUS: Style = Style {
    name: "daedalus",
    font: "Liberation Sans",
    ink: "#14171A",
    grid: true,
    ticks_in: false,
    mirror: false,
    minor: false,
    palette: &["#E5531A", "#4E545B", "#1F77B4", "#2CA02C"],
    frame_w: 1.0,
};
const HEP: Style = Style {
    name: "hep",
    font: "Liberation Sans",
    ink: "#000000",
    grid: false,
    ticks_in: true,
    mirror: true,
    minor: true,
    // Petroff 6-colour palette (colour-blind safe, used by CMS)
    palette: &["#5790fc", "#f89c20", "#e42536", "#964a8b", "#9c9ca1", "#7a21dd"],
    frame_w: 1.2,
};

struct Axis {
    lo: f64,
    hi: f64,
    log: bool,
    p0: f64,
    p1: f64,
}
impl Axis {
    fn map(&self, v: f64) -> f64 {
        let t = if self.log {
            (v.log10() - self.lo.log10()) / (self.hi.log10() - self.lo.log10())
        } else {
            (v - self.lo) / (self.hi - self.lo)
        };
        self.p0 + t * (self.p1 - self.p0)
    }
    /// (major, minor) tick values
    fn ticks(&self) -> (Vec<f64>, Vec<f64>) {
        let (mut maj, mut min) = (vec![], vec![]);
        if self.log {
            let (a, b) = (self.lo.log10().floor() as i32, self.hi.log10().ceil() as i32);
            for e in a..=b {
                for m in 1..10 {
                    let v = m as f64 * 10f64.powi(e);
                    if v < self.lo * 0.999 || v > self.hi * 1.001 {
                        continue;
                    }
                    if m == 1 { maj.push(v) } else { min.push(v) }
                }
            }
        } else {
            let span = self.hi - self.lo;
            let raw = span / 6.0;
            let mag = 10f64.powf(raw.log10().floor());
            let step = [1.0, 2.0, 2.5, 5.0, 10.0].iter().map(|m| m * mag).find(|s| span / s <= 7.0).unwrap();
            let mut v = (self.lo / step).ceil() * step;
            while v <= self.hi + 1e-9 * span {
                maj.push(v);
                v += step;
            }
            let sub = step / 5.0;
            let mut v = (self.lo / sub).ceil() * sub;
            while v <= self.hi + 1e-9 * span {
                if maj.iter().all(|m| (m - v).abs() > 1e-9 * span) {
                    min.push(v)
                }
                v += sub;
            }
        }
        (maj, min)
    }
}

fn fmt_num(v: f64) -> String {
    let s = format!("{:.6}", v);
    let s = s.trim_end_matches('0').trim_end_matches('.').to_string();
    if s == "-0" { "0".into() } else { s.replace('-', "\u{2212}") }
}

fn col(data: &Value, name: &str) -> Vec<Option<f64>> {
    data.get(name)
        .and_then(|c| c.as_array())
        .map(|a| a.iter().map(|v| v.as_f64()).collect())
        .unwrap_or_default()
}

fn esc(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

fn render(item: &Value, st: &Style) -> String {
    let d = &item["description"];
    let data = &item["data"];
    let panel = &d["panels"][0];
    let (w, h) = (480.0, 360.0);
    let (l, r, t, b) = (70.0, 455.0, 25.0, 300.0);
    let sidx: Vec<i64> = data["series"].as_array().unwrap().iter().map(|v| v.as_i64().unwrap()).collect();
    let xs: Vec<f64> = ["x", "x_lo", "x_hi"].iter().flat_map(|c| col(data, c)).flatten().collect();
    let ys: Vec<f64> = ["y", "y_lo", "y_hi"].iter().flat_map(|c| col(data, c)).flatten().collect();
    let range = |vals: &[f64], ax: &Value, log: bool, pad_zero: bool| -> (f64, f64) {
        if let Some(lim) = ax["lim"].as_array() {
            return (lim[0].as_f64().unwrap(), lim[1].as_f64().unwrap());
        }
        let lo = vals.iter().cloned().fold(f64::INFINITY, f64::min);
        let hi = vals.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
        if log { (lo / 1.5, hi * 1.5) } else if pad_zero && lo >= 0.0 { (0.0, hi * 1.1) } else { let p = (hi - lo) * 0.08; (lo - p, hi + p) }
    };
    let xlog = panel["x"]["scale"] == "log";
    let ylog = panel["y"]["scale"] == "log";
    let (x0, x1) = range(&xs, &panel["x"], xlog, false);
    let (y0, y1) = range(&ys, &panel["y"], ylog, true);
    let ax = Axis { lo: x0, hi: x1, log: xlog, p0: l, p1: r };
    let ay = Axis { lo: y0, hi: y1, log: ylog, p0: b, p1: t };
    let id = item["record"]["id"].as_str().unwrap_or("");
    let mut s = String::new();
    writeln!(s, r#"<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{f}, Arial, Helvetica, sans-serif" font-size="13" fill="{ink}" data-mneme-id="{id}" data-phaedra="{n}">"#, f = st.font, ink = st.ink, n = st.name).unwrap();
    writeln!(s, r#"<metadata>{{"mneme_id":"{id}","renderer":"polyidus-spike","phaedra":"{}"}}</metadata>"#, st.name).unwrap();
    writeln!(s, r#"<defs><clipPath id="c"><rect x="{l}" y="{t}" width="{}" height="{}"/></clipPath></defs>"#, r - l, b - t).unwrap();
    let (xmaj, xmin) = ax.ticks();
    let (ymaj, ymin) = ay.ticks();
    if st.grid {
        let mut g = String::new();
        for v in &xmaj { write!(g, "M{:.2} {t}V{b}", ax.map(*v)).unwrap(); }
        for v in &ymaj { write!(g, "M{l} {:.2}H{r}", ay.map(*v)).unwrap(); }
        writeln!(s, "<path d=\"{g}\" stroke=\"#D5D9DD\" stroke-width=\"0.6\" fill=\"none\"/>").unwrap();
    }
    // series
    writeln!(s, r#"<g clip-path="url(#c)">"#).unwrap();
    let series = d["series"].as_array().unwrap();
    for (si, ser) in series.iter().enumerate() {
        let rows: Vec<usize> = (0..sidx.len()).filter(|&i| sidx[i] == si as i64).collect();
        let c = ser["style"]["color"].as_str().map(|c| c.to_string()).unwrap_or(st.palette[si % st.palette.len()].to_string());
        let get = |name: &str| { let v = col(data, name); rows.iter().map(|&i| v.get(i).cloned().flatten()).collect::<Vec<_>>() };
        let (x, y) = (get("x"), get("y"));
        match ser["mark"].as_str().unwrap() {
            "hist" => {
                let (lo, hi) = (get("x_lo"), get("x_hi"));
                let mut p = format!("M{:.2} {:.2}", ax.map(lo[0].unwrap()), ay.map(y0.max(if ylog { y0 } else { 0.0 })));
                for i in 0..rows.len() {
                    let yy = ay.map(y[i].unwrap());
                    write!(p, "V{:.2}H{:.2}", yy, ax.map(hi[i].unwrap())).unwrap();
                }
                write!(p, "V{:.2}", ay.map(if ylog { y0 } else { 0f64.max(y0) })).unwrap();
                writeln!(s, r#"<path d="{p}" fill="none" stroke="{c}" stroke-width="1.5" data-series="{si}"/>"#).unwrap();
            }
            "line" => {
                let pts: Vec<String> = (0..rows.len()).map(|i| format!("{:.2},{:.2}", ax.map(x[i].unwrap()), ay.map(y[i].unwrap()))).collect();
                let dash = if ser["style"]["linestyle"] == "--" { r#" stroke-dasharray="6 3""# } else { "" };
                writeln!(s, r#"<polyline points="{}" fill="none" stroke="{c}" stroke-width="1.8"{dash} data-series="{si}"/>"#, pts.join(" ")).unwrap();
            }
            "band" => {
                let (lo, hi) = (get("y_lo"), get("y_hi"));
                let mut pts: Vec<String> = (0..rows.len()).map(|i| format!("{:.2},{:.2}", ax.map(x[i].unwrap()), ay.map(hi[i].unwrap()))).collect();
                pts.extend((0..rows.len()).rev().map(|i| format!("{:.2},{:.2}", ax.map(x[i].unwrap()), ay.map(lo[i].unwrap()))));
                let a = ser["style"]["alpha"].as_f64().unwrap_or(0.3);
                writeln!(s, r#"<polygon points="{}" fill="{c}" fill-opacity="{a}" stroke="none" data-series="{si}"/>"#, pts.join(" ")).unwrap();
            }
            "markers" => {
                let (el, eh) = (get("ey_lo"), get("ey_hi"));
                writeln!(s, r#"<g data-series="{si}" stroke="{c}" fill="{c}" stroke-width="1.2">"#).unwrap();
                for i in 0..rows.len() {
                    let (px, py) = (ax.map(x[i].unwrap()), ay.map(y[i].unwrap()));
                    if let (Some(a), Some(bb)) = (el.get(i).cloned().flatten(), eh.get(i).cloned().flatten()) {
                        writeln!(s, r#"<path d="M{px:.2} {:.2}V{:.2}"/>"#, ay.map(y[i].unwrap() - a), ay.map(y[i].unwrap() + bb)).unwrap();
                    }
                    writeln!(s, r#"<circle cx="{px:.2}" cy="{py:.2}" r="3.2" data-x="{}" data-y="{}"/>"#, x[i].unwrap(), y[i].unwrap()).unwrap();
                }
                writeln!(s, "</g>").unwrap();
            }
            _ => {}
        }
    }
    writeln!(s, "</g>").unwrap();
    // frame + ticks
    let dir = if st.ticks_in { -1.0 } else { 1.0 };
    let mut tk = String::new();
    let mut lab = String::new();
    for (vals, len, labels) in [(&xmaj, 6.0, true), (&xmin, 3.0, false)] {
        if !labels && !st.minor { continue; }
        for v in vals {
            let px = ax.map(*v);
            write!(tk, "M{px:.2} {b}v{:.1}", dir * len).unwrap();
            if st.mirror { write!(tk, "M{px:.2} {t}v{:.1}", -dir * len).unwrap(); }
            if labels { writeln!(lab, r#"<text x="{px:.2}" y="{:.1}" text-anchor="middle">{}</text>"#, b + 20.0, fmt_num(*v)).unwrap(); }
        }
    }
    for (vals, len, labels) in [(&ymaj, 6.0, true), (&ymin, 3.0, false)] {
        if !labels && !st.minor { continue; }
        for v in vals {
            let py = ay.map(*v);
            write!(tk, "M{l} {py:.2}h{:.1}", -dir * len).unwrap();
            if st.mirror { write!(tk, "M{r} {py:.2}h{:.1}", dir * len).unwrap(); }
            if labels { writeln!(lab, r#"<text x="{:.1}" y="{:.2}" text-anchor="end">{}</text>"#, l - 8.0, py + 4.5, fmt_num(*v)).unwrap(); }
        }
    }
    let frame = if st.mirror || !st.grid { format!("M{l} {t}H{r}V{b}H{l}Z") } else { format!("M{l} {t}V{b}H{r}") };
    writeln!(s, r#"<path d="{frame}" fill="none" stroke="{}" stroke-width="{}"/>"#, st.ink, st.frame_w).unwrap();
    writeln!(s, r#"<path d="{tk}" fill="none" stroke="{}" stroke-width="{}"/>"#, st.ink, st.frame_w * 0.8).unwrap();
    s.push_str(&lab);
    let (xa, ya) = (if st.ticks_in { "end" } else { "middle" }, if st.ticks_in { "end" } else { "middle" });
    let (xpos, ypos) = (if st.ticks_in { r } else { (l + r) / 2.0 }, if st.ticks_in { t } else { (t + b) / 2.0 });
    writeln!(s, r#"<text x="{xpos}" y="{}" text-anchor="{xa}" font-size="14">{}</text>"#, b + 42.0, esc(panel["x"]["label"].as_str().unwrap_or(""))).unwrap();
    writeln!(s, r#"<text transform="translate({},{ypos}) rotate(-90)" text-anchor="{ya}" font-size="14">{}</text>"#, l - 50.0, esc(panel["y"]["label"].as_str().unwrap_or(""))).unwrap();
    // legend
    let mut ly = t + 18.0;
    for (si, ser) in series.iter().enumerate() {
        let c = ser["style"]["color"].as_str().map(|c| c.to_string()).unwrap_or(st.palette[si % st.palette.len()].to_string());
        let sw = match ser["mark"].as_str().unwrap() {
            "markers" => format!(r#"<circle cx="{}" cy="{}" r="3.2" fill="{c}"/>"#, r - 140.0, ly - 4.5),
            "band" => format!(r#"<rect x="{}" y="{}" width="22" height="10" fill="{c}" fill-opacity="0.3"/>"#, r - 151.0, ly - 9.5),
            _ => format!(r#"<path d="M{} {}h22" stroke="{c}" stroke-width="1.8"/>"#, r - 151.0, ly - 4.5),
        };
        writeln!(s, r#"{sw}<text x="{}" y="{ly}">{}</text>"#, r - 122.0, esc(ser["name"].as_str().unwrap())).unwrap();
        ly += 18.0;
    }
    s.push_str("</svg>\n");
    s
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let (input, out) = (&args[1], &args[2]);
    let item: Value = serde_json::from_str(&std::fs::read_to_string(input).unwrap()).unwrap();
    let stem = std::path::Path::new(input).file_name().unwrap().to_str().unwrap().replace(".mneme.json", "");
    for st in [&DAEDALUS, &HEP] {
        let t0 = std::time::Instant::now();
        let svg = render(&item, st);
        let base = format!("{out}/{stem}-{}", st.name);
        std::fs::write(format!("{base}.svg"), &svg).unwrap();
        let t1 = t0.elapsed();
        // PNG via resvg, 2x
        let mut opt = resvg::usvg::Options::default();
        opt.fontdb_mut().load_system_fonts();
        let tree = resvg::usvg::Tree::from_str(&svg, &opt).unwrap();
        let mut pm = resvg::tiny_skia::Pixmap::new(960, 720).unwrap();
        pm.fill(resvg::tiny_skia::Color::WHITE);
        resvg::render(&tree, resvg::tiny_skia::Transform::from_scale(2.0, 2.0), &mut pm.as_mut());
        pm.save_png(format!("{base}.png")).unwrap();
        let t2 = t0.elapsed();
        // PDF via svg2pdf (vector, fonts embedded as subsets)
        let mut o2 = svg2pdf::usvg::Options::default();
        o2.fontdb_mut().load_system_fonts();
        let tree2 = svg2pdf::usvg::Tree::from_str(&svg, &o2).unwrap();
        let pdf = svg2pdf::to_pdf(&tree2, svg2pdf::ConversionOptions::default(), svg2pdf::PageOptions::default()).unwrap();
        std::fs::write(format!("{base}.pdf"), pdf).unwrap();
        eprintln!("{base}: svg {:?} png {:?} pdf {:?}", t1, t2 - t1, t0.elapsed() - t2);
    }
}
