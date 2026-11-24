import {test,expect} from '@playwright/test'

test('a book game marked as completed moves to the closed group and comes back when reactivated',async({page})=>{
  await page.goto('/?section=lessons')
  const active=page.locator('.walk-list:not(.walk-done) .walk-card').filter({hasText:'Partita 7:'})
  await expect(active).toBeVisible()
  await active.getByRole('button',{name:'Segna come completata'}).click()
  await expect(active).toHaveCount(0)
  const group=page.locator('details.walk-done')
  await expect(group.locator('summary')).toHaveText('Partite completate (1)')
  await group.locator('summary').click()
  const done=group.locator('.walk-card').filter({hasText:'Partita 7:'})
  await expect(done.getByRole('button',{name:'Segui la partita →'})).toBeVisible()
  await page.screenshot({path:'test-results/lesson-complete.png',fullPage:true})
  // Shared database: put the game back for the other tests.
  await done.getByRole('button',{name:'Riattiva'}).click()
  await expect(active).toBeVisible()
  await expect(page.locator('details.walk-done')).toHaveCount(0)
})
