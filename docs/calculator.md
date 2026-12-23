# Is this difference real?

You ran two models or prompts on the **same items**, and one passed more often. This page tells you
whether that could easily be chance. There is nothing to install, and your numbers stay in your
browser: the calculator sends and stores nothing.

What matters is not only the two pass rates but the **flips**: the items where one passes and the
other fails.

<style>
.osel-calc { margin: 1em 0 2em; }
.osel-calc fieldset { border: 1px solid var(--md-default-fg-color--light); border-radius: .2rem; margin: 0; padding: .8rem; }
.osel-calc legend { font-weight: 700; padding: 0 .3rem; }
.osel-calc-grid { display: grid; gap: .8rem; grid-template-columns: repeat(auto-fit, minmax(min(11rem, 100%), 1fr)); margin-bottom: .8rem; }
.osel-calc label { display: block; font-weight: 700; margin-bottom: .2rem; }
.osel-calc input, .osel-calc textarea { background: var(--md-default-bg-color); border: 1px solid var(--md-default-fg-color--light); border-radius: .1rem; box-sizing: border-box; color: var(--md-default-fg-color); font: inherit; font-size: max(16px, .8rem); padding: .4rem .5rem; width: 100%; }
.osel-calc textarea { font-family: var(--md-code-font-family, monospace); margin-bottom: .8rem; resize: vertical; }
.osel-calc [aria-invalid="true"] { border: 2px solid currentcolor; }
.osel-calc button[disabled] { cursor: not-allowed; opacity: .5; }
.osel-calc :is(input, textarea, button):focus-visible { outline: 3px solid var(--md-typeset-a-color); outline-offset: 2px; }
.osel-calc-error { font-weight: 700; }
.osel-calc-verdict { font-size: 1.15em; }
.osel-calc td, .osel-calc th { overflow-wrap: anywhere; }
</style>
<noscript><p><strong>The calculator needs JavaScript.</strong> Without it, use <code>osel compare --paired-method auto</code> or <code>vendor/osel_paired.py</code>.</p></noscript>

## Enter the four counts

<form class="osel-calc" id="osel-counts" autocomplete="off" novalidate>
<fieldset>
<legend>Number of items where…</legend>
<div class="osel-calc-grid">
<div><label for="osel-both">Both pass</label><input id="osel-both" type="text" inputmode="numeric" aria-describedby="osel-counts-error"></div>
<div><label for="osel-only-a">Only A passes</label><input id="osel-only-a" type="text" inputmode="numeric" aria-describedby="osel-counts-error"></div>
<div><label for="osel-only-b">Only B passes</label><input id="osel-only-b" type="text" inputmode="numeric" aria-describedby="osel-counts-error"></div>
<div><label for="osel-neither">Neither passes</label><input id="osel-neither" type="text" inputmode="numeric" aria-describedby="osel-counts-error"></div>
</div>
<button class="md-button md-button--primary" type="submit" disabled>Compare A and B</button>
</fieldset>
<div class="osel-calc-error" id="osel-counts-error" role="alert"></div>
<div id="osel-counts-result" role="status"></div>
</form>

To try it, enter 274, 15, 21 and 190. B passes 1.20 points more often, but p = 0.4050 and the
interval runs from −1.18 to +3.57 points, so the 500 items do not settle it.

## Or paste the results

<form class="osel-calc" id="osel-paste" autocomplete="off" novalidate>
<fieldset>
<legend>One line per item</legend>
<label for="osel-columns">A’s result, then B’s result</label>
<p id="osel-paste-help">Use 1 for pass and 0 for fail, separated by a tab, comma, semicolon or space. Two adjacent spreadsheet columns paste correctly. Leave out the header row.</p>
<textarea id="osel-columns" rows="8" spellcheck="false" aria-describedby="osel-paste-help osel-paste-error"></textarea>
<button class="md-button md-button--primary" type="submit" disabled>Compare the columns</button>
</fieldset>
<div class="osel-calc-error" id="osel-paste-error" role="alert"></div>
<div id="osel-paste-result" role="status"></div>
</form>

Both results on a line must belong to the same item. The page can detect a missing value, but not two
columns sorted in different orders.

## Only have the two pass rates?

Two pass rates are not enough for a paired test, because the same rates can come from very different
flips. This form shows the best and worst cases that fit your rates. It does not give a verdict on
your data.

<form class="osel-calc" id="osel-rates" autocomplete="off" novalidate>
<fieldset>
<legend>What the rates allow</legend>
<div class="osel-calc-grid">
<div><label for="osel-items">Number of items</label><input id="osel-items" type="text" inputmode="numeric" aria-describedby="osel-rates-error"></div>
<div><label for="osel-rate-a">Pass rate of A (%)</label><input id="osel-rate-a" type="text" inputmode="decimal" aria-describedby="osel-rates-error"></div>
<div><label for="osel-rate-b">Pass rate of B (%)</label><input id="osel-rate-b" type="text" inputmode="decimal" aria-describedby="osel-rates-error"></div>
</div>
<button class="md-button md-button--primary" type="submit" disabled>Show what is possible</button>
</fieldset>
<div class="osel-calc-error" id="osel-rates-error" role="alert"></div>
<div id="osel-rates-result" role="status"></div>
</form>

<script src="../javascripts/paired-calculator.js"></script>

## How to read the result

- **p-value:** how often a split at least this lopsided would occur if A and B were equally good. It
  is not the probability that they are equal.
- **p of 0.05 or more does not mean "no difference".** It means these items do not settle the
  question. The interval shows which differences are still plausible.
- **At least 6 flips are needed.** With 5 or fewer, even a completely one-sided split cannot reach
  p < 0.05.
- **Detectable gap:** the true gap this many items would catch 80% of the time, assuming the
  disagreement rate you observed. That rate is itself an estimate. It is shown for up to 20,000 items.

## When not to trust it

- **Items must be independent.** Near-duplicates, several questions about one document, or repeated
  runs of the same item make the result look more certain than it is.
- **One planned comparison.** If you tried ten prompts and tested the best one, the p-value is too
  optimistic. See [Comparing runs and statistics](statistics.md).
- **Pass or fail only.** For graded scores, use the paired bootstrap in
  [`osel_paired.py`](vendor.md) or `osel compare`.

## Method

The calculator uses the exact two-sided McNemar test, the Newcombe (1998) method 10 paired interval
and the exact power calculation from [`osel power`](power.md). The test suite compares its numbers
with [`vendor/osel_paired.py`](vendor.md).
