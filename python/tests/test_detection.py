"""Inject real bugs, at the reference width and at widths never captured before."""

import pytest

from uisnap.capture import capture
from uisnap.compare import compare

REFERENCES = [390, 820, 1280]
RANGES = {390: [390, 340, 480, 700], 820: [820, 770, 1000], 1280: [1280, 1030, 1600]}

BUGS = {
    "button cut by its parent": ("cut", "#pay", "e => { e.parentElement.style.cssText = 'overflow:hidden'; e.style.marginLeft = '30px' }"),
    "button pushed off screen": ("cut", "#pay", "e => e.style.transform = 'translateX(50vw)'"),
    "button text cut": ("cut", "#pay span", "e => e.style.cssText = 'width:20px;overflow:hidden;white-space:nowrap;display:block'"),
    "button covered": ("cover", "#pay", "e => e.insertAdjacentHTML('afterend', '<i style=\"display:block;position:relative;margin-top:-30px;height:30px;background:#eee\"></i>')"),
    "wrong button color": ("color", "#pay", "e => e.style.background = '#0066ff'"),
    "veil ignored by CSS checks": ("pixels", "#pay", "e => { const r = e.getBoundingClientRect(); document.body.insertAdjacentHTML('beforeend', `<b style=\"position:absolute;pointer-events:none;background:#fff9;left:${r.left}px;top:${r.top + scrollY}px;width:${r.width}px;height:${r.height}px\"></b>`) }"),
    "wrong text color": ("color", ".price", "e => e.style.color = '#888'"),
    "icon shape changed": ("pixels", ".lock", "e => e.querySelector('path').setAttribute('d', 'M6 9V6a4 4 0 018 0')"),
    "icon replaced": ("pixels", ".lock", "e => e.innerHTML = '<circle cx=\"10\" cy=\"10\" r=\"7\" fill=\"#fff\"/>'"),
    "icon color changed": ("color", "#logo", "e => e.querySelector('circle').setAttribute('fill', '#ff5500')"),
    "icon removed": ("missing", ".lock", "e => e.remove()"),
    "icon drawn empty": ("pixels", ".lock", "e => e.innerHTML = ''"),
    "image broken": ("broken", ".card img", "e => { e.src = 'nope.png' }"),
    "image replaced": ("pixels", ".card img", "e => { e.src = document.querySelectorAll('.card img')[1].src }"),
    "image squashed": ("shape", ".card img", "e => { e.style.height = '60px' }"),
    "text changed": ("text", ".price", "e => e.textContent = '94 €'"),
    "text removed": ("missing", "h1", "e => e.remove()"),
    "corners changed": ("shape", "#pay", "e => e.style.borderRadius = '0'"),
    "border lost": ("shape", ".ghost", "e => e.style.border = '0'"),
    "font changed": ("shape", "h1", "e => e.style.fontFamily = 'Courier New'"),
    "half transparent": ("opacity", "#pay", "e => e.style.opacity = '.5'"),
    "row collapsed": ("layout", ".row", "e => e.style.display = 'block'"),
    "row reversed": ("layout", ".row", "e => e.style.flexDirection = 'row-reverse'"),
    "elements overlap": ("layout", ".row", "e => e.style.marginTop = '-40px'"),
}


@pytest.fixture(scope="module")
def references(browser):
    from pathlib import Path
    page = browser.new_page(viewport={"width": 390, "height": 800})
    page.goto(Path(__file__).with_name("shop.html").as_uri())
    result = {}
    for width in REFERENCES:
        page.set_viewport_size({"width": width, "height": 800})
        result[width] = capture(page)
    page.close()
    return result


CASES = [(ref, width) for ref, widths in RANGES.items() for width in widths]


@pytest.mark.parametrize("ref,width", CASES)
def test_healthy_page_raises_nothing(shop, references, ref, width):
    shop.set_viewport_size({"width": width, "height": 800})
    issues = compare(references[ref], capture(shop), references[ref].images.get)
    assert [i.message for i in issues] == []


@pytest.mark.parametrize("ref,width", CASES)
@pytest.mark.parametrize("bug", BUGS)
def test_bug_is_detected(shop, references, bug, ref, width):
    code, selector, script = BUGS[bug]
    shop.set_viewport_size({"width": width, "height": 800})
    shop.locator(selector).first.evaluate(script)
    issues = compare(references[ref], capture(shop), references[ref].images.get)
    assert code in {i.code for i in issues}, [i.message for i in issues]
