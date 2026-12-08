import {test,expect} from '@playwright/test'
// The profile can take seconds on a long history: starting a game must not wait for it (it once held the board ~4 s).
test('A new game is playable while the archive and the profile are still loading',async({page})=>{
  await page.goto('/')
  await expect(page.locator('.piece-image,.piece')).toHaveCount(32)
  let slow=false
  await page.route('**/api/profile',async route=>{if(slow)await new Promise(r=>setTimeout(r,8000));await route.continue().catch(()=>{})})
  await page.route('**/api/games',async route=>{if(slow&&route.request().method()==='GET')await new Promise(r=>setTimeout(r,8000));await route.continue().catch(()=>{})})
  slow=true
  const created=page.waitForResponse(r=>r.url().endsWith('/api/games')&&r.request().method()==='POST')
  await page.getByRole('button',{name:'Inizia partita'}).click()
  await created
  await expect(page.locator('[data-square="e2"]')).toHaveClass(/can-drag/,{timeout:3000})
  const move=page.waitForResponse(r=>r.url().endsWith('/moves')&&r.request().method()==='POST')
  await page.locator('[data-square="e2"]').click();await page.locator('[data-square="e4"]').click()
  expect((await move).ok()).toBe(true)
})
