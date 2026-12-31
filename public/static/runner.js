// Runs a scripted test on the sample store, in the visitor's own browser.
// It finds things the way a person would, by the words on them, and really clicks and types.

const words = (text) => (text || '').replace(/\s+/g, ' ').trim();
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export class CheckFailed extends Error {
  constructor(evidence) {
    super(`Expected ${evidence.expected}, but saw ${evidence.actual}.`);
    this.evidence = { ...evidence, expected: evidence.expected[0].toUpperCase() + evidence.expected.slice(1), actual: evidence.actual[0].toUpperCase() + evidence.actual.slice(1) };
  }
}
export class Stopped extends Error {}

export class StoreRunner {
  constructor({ frame, cursor, onStep, onAddress, signal, quick }) {
    Object.assign(this, { frame, cursor, onStep, onAddress, signal, quick });
  }

  get doc() { return this.frame.contentDocument; }
  get path() { return this.doc.documentElement.dataset.page || '/'; }

  async open(bugs) {
    const loaded = new Promise((resolve, reject) => {
      this.frame.addEventListener('load', resolve, { once: true });
      setTimeout(() => reject(new Error('The sample store didn’t load. Reload the page and try again.')), 15000);
    });
    this.frame.src = `/store?${bugs ? 'bugs=1&' : ''}run=${Date.now()}#/`;
    await loaded;
    await this.until(() => this.doc?.documentElement.dataset.ready === 'yes', 'the store to load');
  }

  async until(test, what, ms = 3000) {
    const end = performance.now() + ms;
    for (;;) {
      if (this.signal?.aborted) throw new Stopped('Stopped');
      const found = test();
      if (found) return found;
      if (performance.now() > end) throw new CheckFailed({ kind: 'missing', expected: what, actual: 'nothing like it on the page' });
      await pause(30);
    }
  }

  async step(name, action) {
    if (this.signal?.aborted) throw new Stopped('Stopped');
    this.onStep({ name, state: 'running' });
    try {
      await action();
      this.onAddress(this.path);
      await pause(this.quick ? 0 : 260);
      this.onStep({ name, state: 'passed' });
    } catch (error) {
      if (error instanceof CheckFailed) {
        this.onStep({ name, state: 'failed' });
        error.evidence.step = name;
        error.evidence.page = this.path;
      }
      throw error;
    }
  }

  async point(element) {
    const view = this.frame.contentWindow;
    let box = element.getBoundingClientRect();
    if (box.top < 0 || box.bottom > view.innerHeight) {
      view.scrollTo(0, view.scrollY + box.top - view.innerHeight / 2);
      box = element.getBoundingClientRect();
    }
    this.cursor.hidden = false;
    const across = Math.min(box.width / 2, 60);
    this.cursor.style.transform = `translate(${box.left + across}px, ${box.top + box.height / 2}px)`;
    await pause(this.quick ? 0 : 380);
  }

  async click(name) {
    const matches = (element) => words(element.getAttribute('aria-label') || element.textContent) === name;
    const target = await this.until(() => [...this.doc.querySelectorAll('a, button')].find(matches), `a link or button called “${name}”`);
    await this.point(target);
    target.click();
    await pause(this.quick ? 5 : 160);
  }

  async type(label, value) {
    const field = await this.until(() => [...this.doc.querySelectorAll('label')].find((item) => words(item.textContent) === label)?.querySelector('input'), `a field called “${label}”`);
    await this.point(field);
    field.value = '';
    for (const letter of value) {
      field.value += letter;
      field.dispatchEvent(new Event('input', { bubbles: true }));
      if (!this.quick) await pause(18);
    }
    field.dispatchEvent(new Event('change', { bubbles: true }));
  }

  mark(element) { element.style.outline = '3px solid #ef4444'; element.style.outlineOffset = '4px'; }

  async heading(expected, linkName) {
    const title = await this.until(() => this.doc.querySelector('h1'), 'a page heading');
    await this.point(title);
    const actual = words(title.textContent);
    if (actual === expected) return;
    this.mark(title);
    throw new CheckFailed({ kind: 'heading', expected: `a page headed “${expected}”`, actual: `“${actual}”`, linkName });
  }

  async shows(text) {
    await this.until(() => words(this.doc.querySelector('main').innerText).includes(text), `the words “${text}”`);
  }

  async total(price, count) {
    const element = await this.until(() => this.doc.querySelector('[data-total]'), 'an order total');
    await this.point(element);
    const actual = Number(element.textContent.replace(/[^0-9.]/g, ''));
    if (actual === price * count) return;
    this.mark(element);
    throw new CheckFailed({
      kind: 'total', price, count, sum: actual,
      expected: `an order total of $${(price * count).toFixed(2)} (${count} × $${price.toFixed(2)})`,
      actual: `$${actual.toFixed(2)}`,
    });
  }
}

export const scenarios = [
  {
    id: 'checkout',
    name: 'Checkout flow',
    scenario: 'Put two lamps in the cart, check the order total, and place the order',
    async run(t) {
      await t.step('Add a walnut desk lamp to the cart', () => t.click('Add Walnut desk lamp to cart'));
      await t.step('Open the cart', () => t.click('Cart (1)'));
      await t.step('Change the quantity to 2', () => t.type('Quantity', '2'));
      await t.step('Go to checkout', () => t.click('Check out'));
      await t.step('Check the total is $96.00', () => t.total(48, 2));
      await t.step('Enter a name', () => t.type('Full name', 'Sam Sample'));
      await t.step('Place the order', () => t.click('Place order'));
      await t.step('Check the order went through', () => t.heading('Order placed'));
    },
  },
  {
    id: 'login',
    name: 'Login flow',
    scenario: 'Check a wrong password is refused, then sign in and reach the account page',
    async run(t) {
      await t.step('Open the sign-in page', () => t.click('Sign in'));
      await t.step('Enter the email', () => t.type('Email', 'sam@example.com'));
      await t.step('Enter a wrong password', () => t.type('Sample password', 'lamp-0000'));
      await t.step('Try to sign in', () => t.click('Sign in to account'));
      await t.step('Check it was refused', () => t.shows('don’t match'));
      await t.step('Enter the right password', () => t.type('Sample password', 'lamp-1234'));
      await t.step('Sign in', () => t.click('Sign in to account'));
      await t.step('Check the account page opens', () => t.heading('Welcome back, Sam'));
    },
  },
  {
    id: 'navigation',
    name: 'Navigation test',
    scenario: 'Open every link in the footer and check each page is really there',
    async run(t) {
      for (const [link, title] of [['Shipping', 'Shipping'], ['Returns', 'Returns'], ['About us', 'About us'], ['Shop', 'Things for a warm room']]) {
        await t.step(`Open “${link}”`, () => t.click(link));
        await t.step(`Check the ${link} page is there`, () => t.heading(title, link));
      }
    },
  },
];
