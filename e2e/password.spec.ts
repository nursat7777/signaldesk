import { test, expect } from '@playwright/test';
const password='Disposable Playwright passphrase 69!';

test('E18 #70 registration validates confirmation and creates isolated persisted workspace',async({page})=>{
  const email=`signup-${Date.now()}@fixture.test`;
  await page.goto('/');
  await page.getByRole('button',{name:'New here? Create account',exact:true}).click();
  await page.getByLabel('Name',{exact:true}).fill('Registration Browser');
  await page.getByLabel('Email',{exact:true}).fill(email);
  await page.getByLabel('Password',{exact:true}).fill(password);
  await page.getByLabel('Confirm password',{exact:true}).fill(password+'different');
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Passwords do not match');
  await page.getByLabel('Confirm password',{exact:true}).fill(password);
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Performance intelligence',exact:true})).toBeVisible();
  const me=await (await page.request.get('/api/me')).json();
  expect(me.role).toBe('marketer');
  const clients=await (await page.request.get('/api/clients')).json();
  expect(clients).toHaveLength(1);
  expect(me.clientIds).toEqual([clients[0].id]);
  expect((await page.request.get('/api/users')).status()).toBe(403);
  await page.getByRole('button',{name:'New campaign',exact:true}).click();
  await page.getByLabel('Name',{exact:true}).fill('Registered campaign');
  await page.getByRole('button',{name:'Save changes',exact:true}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.reload();
  await expect(page.getByText('Registered campaign',{exact:true})).toBeVisible();
});

test('E19 #71 password sign-in rejects wrong credentials and logout revokes session',async({page})=>{
  const email=`login-${Date.now()}@fixture.test`;
  await page.goto('/');
  await page.getByRole('button',{name:'New here? Create account',exact:true}).click();
  await page.getByLabel('Name',{exact:true}).fill('Login Browser');
  await page.getByLabel('Email',{exact:true}).fill(email);
  await page.getByLabel('Password',{exact:true}).fill(password);
  await page.getByLabel('Confirm password',{exact:true}).fill(password);
  await page.getByRole('button',{name:'Create account',exact:true}).click();
  await Promise.all([
    page.waitForResponse(r => r.url().endsWith('/api/auth/logout') && r.request().method() === 'POST').then(r => expect(r.status()).toBe(204)),
    page.getByRole('button',{name:'Sign out',exact:true}).click(),
  ]);
  await page.getByRole('button',{name:'Already registered? Sign in',exact:true}).click();
  await page.getByLabel('Email',{exact:true}).fill(email);
  await page.getByLabel('Password',{exact:true}).fill('Wrong password long enough');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Incorrect email or password');
  expect((await page.request.get('/api/me')).status()).toBe(401);
  await page.getByLabel('Password',{exact:true}).fill(password);
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Performance intelligence',exact:true})).toBeVisible();
  await page.reload();
  await Promise.all([
    page.waitForResponse(r => r.url().endsWith('/api/auth/logout') && r.request().method() === 'POST').then(r => expect(r.status()).toBe(204)),
    page.getByRole('button',{name:'Sign out',exact:true}).click(),
  ]);
  expect((await page.request.get('/api/me')).status()).toBe(401);
});
