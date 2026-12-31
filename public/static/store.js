// A small made-up shop to run tests against. Open it with ?bugs=1 to switch on two planted bugs.
const bugs = new URLSearchParams(location.search).get('bugs') === '1';

const goods = [
  { id: 'lamp', name: 'Walnut desk lamp', price: 48, art: '<path d="M46 60h28M60 60V34M44 34h32L68 14H52z"/>' },
  { id: 'throw', name: 'Wool throw', price: 72, art: '<path d="M36 18h48v40H36zM36 28h48M36 38h48M36 48h48"/>' },
  { id: 'mug', name: 'Stoneware mug', price: 18, art: '<path d="M44 22h28v36H44zM72 30h10v18H72"/>' },
];
const helpPages = {
  '/shipping': ['Shipping', 'Orders leave the workshop in two working days.'],
  '/returns': ['Returns', 'Send anything back within 30 days for a refund.'],
  '/about': ['About us', 'Two people, one workshop, a lot of lamps.'],
};
// Bug 1: the Returns link points at a page that doesn't exist.
const footer = [['Shop', '/'], ['Shipping', '/shipping'], ['Returns', bugs ? '/returns-policy' : '/returns'], ['About us', '/about']];

const cart = new Map();
let shopper = null;
const page = document.getElementById('page');
const money = (amount) => `$${amount.toFixed(2)}`;
const lines = () => [...cart].map(([id, count]) => ({ ...goods.find((good) => good.id === id), count }));

function orderTotal() {
  // Bug 2: the total forgets how many of each item were ordered.
  return lines().reduce((sum, line) => sum + line.price * (bugs ? 1 : line.count), 0);
}

const views = {
  '/': () => `<h1>Things for a warm room</h1><div class="goods">${goods.map((good) => `
    <article class="good"><svg viewBox="0 0 120 74" fill="none" stroke="#7a3b12" stroke-width="3" aria-hidden="true">${good.art}</svg>
    <h2>${good.name}</h2><p>${money(good.price)}</p>
    <button type="button" data-add="${good.id}" aria-label="Add ${good.name} to cart">Add to cart</button></article>`).join('')}</div>`,
  '/account': () => (shopper
    ? `<h1>Welcome back, ${shopper}</h1><p>You have no open orders.</p>`
    : `<h1>Sign in</h1><form data-form="signin" novalidate>
       <label>Email <input name="email" type="email" autocomplete="off"></label>
       <label>Sample password <input name="password" type="text" autocomplete="off"></label>
       <p class="problem" role="alert" hidden></p><button>Sign in to account</button>
       <p class="note">Sample account: sam@example.com with lamp-1234</p></form>`),
  '/cart': () => (cart.size
    ? `<h1>Your cart</h1>${lines().map((line) => `<div class="line"><span>${line.name}<br><span class="note">${money(line.price)} each</span></span>
       <label>Quantity <input type="number" min="1" max="9" value="${line.count}" data-count="${line.id}"></label></div>`).join('')}
       <p></p><button type="button" data-go="/checkout">Check out</button>`
    : '<h1>Your cart</h1><p>It’s empty.</p>'),
  '/checkout': () => (cart.size
    ? `<h1>Checkout</h1>${lines().map((line) => `<div class="line"><span>${line.count} × ${line.name}</span><span>${money(line.price)} each</span></div>`).join('')}
       <p class="total"><span>Order total</span><span data-total>${money(orderTotal())}</span></p>
       <form data-form="order" novalidate><label>Full name <input name="name" autocomplete="off"></label>
       <p class="problem" role="alert" hidden></p><button>Place order</button></form>`
    : '<h1>Checkout</h1><p>Your cart is empty.</p>'),
  '/thanks': () => '<h1>Order placed</h1><p>Thank you. This is a sample store, so nothing will be sent.</p>',
};

function show() {
  const path = location.hash.slice(1) || '/';
  const help = helpPages[path];
  page.innerHTML = help ? `<h1>${help[0]}</h1><p>${help[1]}</p>` : (views[path]?.() ?? '<h1>Page not found</h1><p>There’s no page at this address.</p>');
  document.getElementById('cartLink').textContent = `Cart (${[...cart.values()].reduce((sum, count) => sum + count, 0)})`;
  document.getElementById('accountLink').textContent = shopper ? 'Account' : 'Sign in';
  document.getElementById('footerLinks').innerHTML = footer.map(([name, to]) => `<a href="#${to}">${name}</a>`).join(' ');
  document.documentElement.dataset.page = path;
}

page.addEventListener('click', (event) => {
  const { add, go } = event.target.dataset;
  if (add) { cart.set(add, (cart.get(add) || 0) + 1); show(); }
  if (go) location.hash = go;
});
page.addEventListener('change', (event) => {
  const id = event.target.dataset.count;
  if (id) { cart.set(id, Math.min(9, Math.max(1, parseInt(event.target.value, 10) || 1))); show(); }
});
page.addEventListener('submit', (event) => {
  event.preventDefault();
  const form = event.target;
  const problem = form.querySelector('.problem');
  const fields = Object.fromEntries(new FormData(form));
  if (form.dataset.form === 'signin') {
    if (fields.email === 'sam@example.com' && fields.password === 'lamp-1234') { shopper = 'Sam'; show(); return; }
    problem.textContent = 'That email and password don’t match.';
    problem.hidden = false;
  } else if (!fields.name.trim()) {
    problem.textContent = 'Enter your name.';
    problem.hidden = false;
  } else {
    cart.clear();
    location.hash = '/thanks';
  }
});
addEventListener('hashchange', show);
show();
document.documentElement.dataset.ready = 'yes';
