/*
 * "Is this difference real?" calculator (docs/calculator.md).
 *
 * Part 1 is pure functions giving the same numbers as vendor/osel_paired.py: exact two-sided
 * McNemar p-value, Newcombe (1998) method 10 paired interval at 95%, and the minimum detectable
 * gap. tests/test_docs_calculator.py compares the two through Node. Part 2 connects them to the
 * page. Everything runs in the browser: no dependencies and no network requests. User input is only
 * ever written to the page with textContent.
 */
(function () {
  "use strict";

  // ---- Part 1: statistics --------------------------------------------------------------------

  const Z = 1.9599639845400536; // statistics.NormalDist().inv_cdf(0.975), 95% interval
  const ALPHA = 0.05;
  const POWER = 0.8;
  const MAX_ITEMS = 1000000;
  const MAX_ITEMS_POWER = 20000; // above this the exact power sum is too slow for a web page

  // Binomial(m, 1/2) probabilities for i = 0..floor(m/2), relative to the largest one. Working
  // relative to the mode avoids both huge binomials and 2^-m, which underflows from m = 1075.
  function halfTerms(m) {
    const mode = Math.floor(m / 2);
    const terms = new Float64Array(mode + 1);
    let v = 1;
    let sum = 1;
    terms[mode] = 1;
    for (let i = mode; i > 0; i--) {
      v = (v * i) / (m - i + 1);
      terms[i - 1] = v;
      sum += v;
    }
    // By symmetry the other half is a mirror image; for even m the mode is not repeated.
    return { terms: terms, total: m % 2 === 0 ? 2 * sum - 1 : 2 * sum };
  }

  function mcnemarExact(b, c) {
    if (Math.abs(b - c) <= 1) return 1; // the doubled tail is at least the whole distribution
    const h = halfTerms(b + c);
    let tail = 0;
    for (let i = 0; i <= Math.min(b, c); i++) tail += h.terms[i];
    return Math.min(1, (2 * tail) / h.total);
  }

  function wilson(k, n) {
    const z2 = Z * Z;
    const p = k / n;
    const centre = (p + z2 / (2 * n)) / (1 + z2 / n);
    const half = (Z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n))) / (1 + z2 / n);
    return [k === 0 ? 0 : Math.max(0, centre - half), k === n ? 1 : Math.min(1, centre + half)];
  }

  // Interval for p_B - p_A. onlyA = A passes and B fails; onlyB = B passes and A fails.
  function newcombe(both, onlyA, onlyB, neither) {
    const n = both + onlyA + onlyB + neither;
    const pB = (both + onlyB) / n;
    const pA = (both + onlyA) / n;
    const [l1, u1] = wilson(both + onlyB, n);
    const [l2, u2] = wilson(both + onlyA, n);
    let num = both * neither - onlyB * onlyA;
    if (num > 0) num = Math.max(num - n / 2, 0);
    const den = Math.sqrt(
      (both + onlyB) * (onlyA + neither) * (both + onlyA) * (onlyB + neither)
    );
    const phi = den > 0 ? num / den : 0;
    const theta = pB - pA;
    const dl = (pB - l1) ** 2 - 2 * phi * (pB - l1) * (u2 - pA) + (u2 - pA) ** 2;
    const du = (u1 - pB) ** 2 - 2 * phi * (u1 - pB) * (pA - l2) + (pA - l2) ** 2;
    return [
      Math.max(-1, theta - Math.sqrt(Math.max(dl, 0))),
      Math.min(1, theta + Math.sqrt(Math.max(du, 0))),
    ];
  }

  // Largest k whose exact p-value for the split (k, d - k) is at most ALPHA; -1 if none.
  function threshold(d) {
    const h = halfTerms(d);
    let tail = 0;
    let k = -1;
    while (k + 1 < h.terms.length) {
      tail += h.terms[k + 1];
      if (2 * tail > ALPHA * h.total) break;
      k++;
    }
    return k;
  }

  // Binomial(n, p) probabilities within 8 standard deviations of the mode (the rest is
  // below 1e-14), normalised to sum to 1.
  function binomWindow(n, p) {
    if (p <= 0) return { lo: 0, vals: [1] };
    if (p >= 1) return { lo: n, vals: [1] };
    const mode = Math.min(n, Math.floor((n + 1) * p));
    const w = Math.floor(8 * Math.sqrt(n * p * (1 - p))) + 30;
    const lo = Math.max(0, mode - w);
    const hi = Math.min(n, mode + w);
    const r = p / (1 - p);
    const vals = new Float64Array(hi - lo + 1);
    let sum = 1;
    let v = 1;
    vals[mode - lo] = 1;
    for (let k = mode; k < hi; k++) {
      v = ((v * (n - k)) / (k + 1)) * r;
      vals[k + 1 - lo] = v;
      sum += v;
    }
    v = 1;
    for (let k = mode; k > lo; k--) {
      v = (v * k) / (n - k + 1) / r;
      vals[k - 1 - lo] = v;
      sum += v;
    }
    for (let i = 0; i < vals.length; i++) vals[i] /= sum;
    return { lo: lo, vals: vals };
  }

  // Power of the exact McNemar test as a function of the true gap.
  function powerFunction(n, pDisc) {
    const dw = binomWindow(n, pDisc);
    const ks = Array.from(dw.vals, (_, i) => threshold(dw.lo + i));
    return function (delta) {
      const q = Math.min(1, Math.max(0, (1 + Math.abs(delta) / pDisc) / 2));
      let total = 0;
      for (let i = 0; i < ks.length; i++) {
        const k = ks[i];
        if (k < 0) continue;
        const d = dw.lo + i;
        const bw = binomWindow(d, q);
        const bHi = bw.lo + bw.vals.length - 1;
        let rej = 0;
        for (let b = bw.lo; b <= Math.min(k, bHi); b++) rej += bw.vals[b - bw.lo];
        for (let b = Math.max(d - k, bw.lo, k + 1); b <= bHi; b++) rej += bw.vals[b - bw.lo];
        total += dw.vals[i] * rej;
      }
      return Math.min(1, Math.max(0, total));
    };
  }

  // Smallest true gap detected with 80% power; Infinity if none is. Same bisection as osel.
  function minDetectable(n, pDisc) {
    const power = powerFunction(n, pDisc);
    let hi = pDisc;
    if (power(hi) < POWER) return Infinity;
    let lo = 0;
    while (hi - lo > 1e-5) {
      const mid = (lo + hi) / 2;
      if (power(mid) >= POWER) hi = mid;
      else lo = mid;
    }
    return hi;
  }

  function compare(both, onlyA, onlyB, neither) {
    const n = both + onlyA + onlyB + neither;
    const [low, high] = newcombe(both, onlyA, onlyB, neither);
    return {
      n: n,
      onlyA: onlyA,
      onlyB: onlyB,
      rateA: (both + onlyA) / n,
      rateB: (both + onlyB) / n,
      diff: (onlyB - onlyA) / n,
      low: low,
      high: high,
      p: mcnemarExact(onlyA, onlyB),
    };
  }

  // ---- Input checking (throws InputError; `field` is the index of the field at fault) ----------

  class InputError extends Error {
    constructor(message, field) {
      super(message);
      this.field = field || 0;
    }
  }

  function wholeNumber(text, label, field) {
    const t = text.trim();
    if (t === "") throw new InputError(label + ": enter a whole number (0 is allowed).", field);
    if (!/^[0-9]+$/.test(t)) {
      throw new InputError(
        label + ": use digits only, with no sign, decimal point, comma or % (for example 1204).",
        field
      );
    }
    const v = Number(t);
    if (v > MAX_ITEMS) {
      throw new InputError(label + ": this page handles up to 1,000,000 items.", field);
    }
    return v;
  }

  function parseCounts(texts) {
    const labels = ["Both pass", "Only A passes", "Only B passes", "Neither passes"];
    const counts = texts.map((t, i) => wholeNumber(t, labels[i], i));
    const n = counts.reduce((x, y) => x + y, 0);
    if (n === 0) throw new InputError("All four counts are 0. Enter at least one item.", 0);
    if (n > MAX_ITEMS) throw new InputError("This page handles up to 1,000,000 items in total.", 0);
    return counts;
  }

  function quote(s) {
    return "“" + (s.length > 20 ? s.slice(0, 20) + "…" : s) + "”";
  }

  // Two columns of 0/1, one item per line, A first. Returns the four counts.
  function parsePasted(text) {
    const lines = text.split(/\r\n|\r|\n/);
    while (lines.length && lines[lines.length - 1].trim() === "") lines.pop();
    if (!lines.length) {
      throw new InputError("Nothing to read yet. Paste one line per item: A’s result, then B’s.");
    }
    if (lines.length > MAX_ITEMS) throw new InputError("This page handles up to 1,000,000 items.");
    const counts = [0, 0, 0, 0];
    lines.forEach(function (line, i) {
      const where = "Line " + (i + 1) + ": ";
      if (line.trim() === "") {
        throw new InputError(
          where + "is blank. Every line needs a result for both A and B; remove the line or fill it in."
        );
      }
      // With an explicit separator an empty cell stays visible, so a missing result is an error.
      const cells = /[\t,;]/.test(line)
        ? line.split(/[\t,;]/).map((s) => s.trim())
        : line.trim().split(/\s+/);
      if (cells.length !== 2) {
        throw new InputError(
          where + "found " + cells.length + (cells.length === 1 ? " value" : " values") +
            ", expected exactly 2 (A’s result, then B’s). The columns may be misaligned."
        );
      }
      cells.forEach(function (cell, j) {
        if (cell === "0" || cell === "1") return;
        const side = j === 0 ? "A" : "B";
        throw new InputError(
          cell === ""
            ? where + "the result for " + side + " is missing. The columns may be misaligned."
            : where + quote(cell) + " is not 0 or 1. Use 1 for pass and 0 for fail" +
              (i === 0 ? ", and leave out any header row." : ".")
        );
      });
      counts[cells[0] === "1" ? (cells[1] === "1" ? 0 : 1) : cells[1] === "1" ? 2 : 3]++;
    });
    return counts;
  }

  // Whole pass counts out of n that print as the given percentage at the given precision.
  function countRange(text, label, field, n) {
    const t = text.trim().replace(/\s*%$/, "");
    const m = /^([0-9]{1,3})(?:\.([0-9]{0,8}))?$/.exec(t);
    if (!m || Number(t) > 100) {
      throw new InputError(label + ": enter a percentage from 0 to 100, for example 72.5.", field);
    }
    // Integer arithmetic: rate = units / 10^dec percent, and |100 k / n - rate| <= half a unit.
    const dec = (m[2] || "").length;
    const units = BigInt(m[1] + (m[2] || ""));
    const N = BigInt(n);
    const scale = 200n * 10n ** BigInt(dec);
    const loNum = (2n * units - 1n) * N;
    const hiNum = (2n * units + 1n) * N;
    const lo = loNum <= 0n ? 0 : Number((loNum + scale - 1n) / scale);
    const hi = Math.min(n, Number(hiNum / scale));
    if (lo > hi) {
      throw new InputError(
        label + ": no whole number of passes out of " + n + " rounds to " + t + "%. Check the number " +
          "of items, and that the rate was rounded rather than cut short (2 of 3 is 66.7%, not 66.6%).",
        field
      );
    }
    return [lo, hi];
  }

  // What two bare pass rates allow. Fewest possible flips gives the smallest possible p-value.
  function ratesOnly(texts) {
    const n = wholeNumber(texts[0], "Number of items", 0);
    if (n === 0) throw new InputError("Number of items: must be at least 1.", 0);
    const a = countRange(texts[1], "Pass rate of A", 1, n);
    const b = countRange(texts[2], "Pass rate of B", 2, n);
    // Of the pass counts that print as these rates, the pair furthest apart with the fewest flips
    // gives the smallest p-value; the closest pair with the most flips gives the largest.
    const far = b[1] - a[0] >= a[1] - b[0] ? [a[0], b[1]] : [a[1], b[0]];
    const same = Math.max(a[0], b[0]);
    const near = a[1] < b[0] ? [a[1], b[0]] : b[1] < a[0] ? [a[0], b[1]] : [same, same];
    const split = function (passA, passB, mostFlips) {
      const extra = mostFlips ? Math.min(passA, passB, n - passA, n - passB) : 0;
      const onlyA = Math.max(0, passA - passB) + extra;
      const onlyB = Math.max(0, passB - passA) + extra;
      return { passA: passA, passB: passB, onlyA: onlyA, onlyB: onlyB, p: mcnemarExact(onlyA, onlyB) };
    };
    return {
      n: n,
      exact: a[0] === a[1] && b[0] === b[1],
      best: split(far[0], far[1], false),
      worst: split(near[0], near[1], true),
    };
  }

  // ---- Wording ---------------------------------------------------------------------------------

  // |100 x| with two decimals, or more when needed: a value close to 0 or 100 keeps two significant
  // digits of its distance, so rounding never turns it into exactly 0 or 100.
  function hundredths(x) {
    const v = 100 * Math.abs(x);
    const distance = Math.min(v, Math.abs(100 - v));
    if (distance < 1e-10) return v.toFixed(2); // 0 or 100 up to floating-point error
    return v.toFixed(Math.max(2, 1 - Math.floor(Math.log10(distance))));
  }

  const pct = (x) => hundredths(x) + "%";

  // Two pass rates, with enough decimals that different rates never print as the same number.
  function ratePair(a, b) {
    let s = [hundredths(a), hundredths(b)];
    for (let d = 3; a !== b && Number(s[0]) === Number(s[1]) && d <= 12; d++) {
      s = [(100 * a).toFixed(d), (100 * b).toFixed(d)];
    }
    return s.map((t) => t + "%");
  }
  const count = (k, one, many) => k.toLocaleString("en-US") + " " + (k === 1 ? one : many);

  function points(x, signed) {
    const s = hundredths(x);
    return (signed && Number(s) !== 0 ? (x < 0 ? "−" : "+") : "") + s + " points";
  }

  function formatP(p) {
    if (p < 0.0001) return "< 0.0001";
    let s = p.toFixed(4);
    // Never let rounding hide which side of 0.05 the value is on.
    for (let d = 5; Number(s) === ALPHA && d < 15; d++) s = p.toFixed(d);
    return s;
  }

  // "between 1.20 points worse and 3.60 points better than A"
  function rangeForB(low, high) {
    const side = (x) => points(x, false) + (x < 0 ? " worse" : " better");
    return "between " + side(low) + " and " + side(high) + " than A";
  }

  // Returns { title, notes[] }.
  function verdict(r) {
    const flips = r.onlyA + r.onlyB;
    const excludesZero = r.low > 0 || r.high < 0;
    const range = "The 95% interval puts B " + rangeForB(r.low, r.high) + ".";
    if (r.p < ALPHA) {
      const better = r.onlyB > r.onlyA ? "B" : "A";
      const notes = [
        "If A and B were equally good, a split at least this lopsided would be unusual (p " +
          (r.p < 0.0001 ? "" : "= ") + formatP(r.p) + "). " + range,
        "This is not a statement about size: the difference may be too small to matter. Judge that " +
          "from the interval.",
      ];
      if (!excludesZero) {
        notes.push("The interval still includes zero, so treat this as a borderline result.");
      }
      return { title: "Evidence of a difference: " + better + " did better on these items", notes: notes };
    }
    const notes = [];
    if (flips === 0) {
      notes.push(
        "A and B got the same result on every item, so these items carry no information about " +
          "which one is better."
      );
    } else if (mcnemarExact(0, flips) >= ALPHA) {
      notes.push(
        "A and B disagreed on only " + count(flips, "item", "items") + ". No split of " +
          (flips === 1 ? "1 disagreement" : flips + " disagreements") +
          " can reach p < 0.05; it takes at least 6. More items are needed to tell."
      );
    }
    notes.push("This does not show that A and B are equally good. " + range);
    if (excludesZero) {
      notes.push(
        "The interval excludes zero, but the exact test does not reach p < 0.05. The interval is " +
          "approximate and can exclude zero when the exact test does not, especially with few " +
          "flips, so treat this as unsettled."
      );
    }
    return { title: "Not settled: these results do not show which one is better", notes: notes };
  }

  function detectableNote(r) {
    const flips = r.onlyA + r.onlyB;
    if (flips === 0 || r.n > MAX_ITEMS_POWER) return null;
    const rate = flips / r.n;
    const gap = minDetectable(r.n, rate);
    const setting =
      "With " + count(r.n, "item", "items") + " and this disagreement rate (" + pct(rate) + "), ";
    return gap === Infinity
      ? setting + "no true gap would be detected with 80% power."
      : setting + "a true gap of about " + points(gap, false) +
          " or more would be detected with 80% power. Smaller real gaps are often missed.";
  }

  // The full result as plain data, so the page only has to print it.
  function report(counts) {
    const r = compare(counts[0], counts[1], counts[2], counts[3]);
    const v = verdict(r);
    const note = detectableNote(r);
    const rates = ratePair(r.rateA, r.rateB);
    return {
      title: v.title,
      notes: note ? v.notes.concat(note) : v.notes,
      rows: [
        ["Items", r.n.toLocaleString("en-US")],
        ["Pass rate of A", rates[0]],
        ["Pass rate of B", rates[1]],
        ["Difference (B − A)", points(r.diff, true)],
        ["95% interval (Newcombe, paired)", points(r.low, true) + " to " + points(r.high, true)],
        ["Exact McNemar p-value (two-sided)", formatP(r.p)],
        ["Flips: only A passes", r.onlyA.toLocaleString("en-US")],
        ["Flips: only B passes", r.onlyB.toLocaleString("en-US")],
      ],
    };
  }

  function ratesReport(texts) {
    const r = ratesOnly(texts);
    const num = (x) => x.toLocaleString("en-US");
    const split = (s) =>
      "A passes " + num(s.passA) + ", B passes " + num(s.passB) + "; " + num(s.onlyA) + " only A, " +
      num(s.onlyB) + " only B; p " + (s.p < 0.0001 ? "" : "= ") + formatP(s.p);
    let title = "Cannot tell from pass rates alone";
    let note =
      "The answer depends on how many items flipped each way, and pass rates do not say. The table " +
      "shows the most and least favourable flips that fit these rates.";
    if (r.best.p >= ALPHA) {
      title = "These rates cannot reach p < 0.05, whatever the flips";
      note =
        "Even the most favourable flips that fit these rates give p of 0.05 or more. That does not " +
        "show A and B are equally good: this many items cannot settle a gap this small.";
    } else if (r.worst.p < ALPHA) {
      title = "These rates reach p < 0.05, whatever the flips";
      note =
        "Even the least favourable flips that fit these rates give p below 0.05, provided A and B " +
        "were scored on the same items. The flips are still needed for the interval.";
    }
    const notes = [
      note,
      "Count the items only A passes and the items only B passes, then use the first form.",
    ];
    if (!r.exact) {
      notes.push("The rates are rounded, so more than one pass count fits. The table allows for that.");
    }
    return {
      title: title,
      notes: notes,
      rows: [
        ["Items", num(r.n)],
        ["Best case (fewest flips)", split(r.best)],
        ["Worst case (most flips)", split(r.worst)],
      ],
    };
  }

  // ---- Part 2: the page ------------------------------------------------------------------------

  function element(tag, text) {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function show(output, rep) {
    const title = element("p");
    title.className = "osel-calc-verdict";
    title.appendChild(element("strong", rep.title));
    const table = element("table");
    const body = element("tbody");
    rep.rows.forEach(function (row) {
      const tr = element("tr");
      const th = element("th", row[0]);
      th.setAttribute("scope", "row");
      tr.appendChild(th);
      tr.appendChild(element("td", row[1]));
      body.appendChild(tr);
    });
    table.appendChild(body);
    output.replaceChildren(title, ...rep.notes.map((n) => element("p", n)), table);
  }

  function connect(formId, compute) {
    const form = document.getElementById(formId);
    if (!form) return;
    const fields = Array.from(form.querySelectorAll("input, textarea"));
    const button = form.querySelector("button");
    const output = document.getElementById(formId + "-result");
    const error = document.getElementById(formId + "-error");
    const clear = function () {
      output.replaceChildren();
      error.textContent = "";
      fields.forEach((f) => f.removeAttribute("aria-invalid"));
    };
    form.addEventListener("input", clear); // never leave a result beside different input
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clear();
      try {
        show(output, compute(fields.map((f) => f.value)));
      } catch (e) {
        if (!(e instanceof InputError)) throw e;
        error.textContent = e.message;
        fields[e.field].setAttribute("aria-invalid", "true");
        fields[e.field].focus();
      }
    });
    button.disabled = false;
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      compare, mcnemarExact, minDetectable, powerFunction, parseCounts, parsePasted, ratesOnly,
      ratesReport, report, verdict, formatP,
    };
  } else {
    connect("osel-counts", (texts) => report(parseCounts(texts)));
    connect("osel-paste", (texts) => report(parsePasted(texts[0])));
    connect("osel-rates", ratesReport);
  }
})();
