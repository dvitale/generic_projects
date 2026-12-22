import {test,expect} from '@playwright/test'

test('A win that slipped away is replayed from Drill and counts once converted',async({page,request})=>{
  // Qc7 stalemates a won game; Qc8 mates.
  const created=await request.post('/api/games',{data:{fen:'k7/8/1K6/8/8/8/2Q5/8 w - - 0 1',color:'w',elo:600}})
  expect(created.ok(),await created.text()).toBeTruthy()
  const game=await created.json()
  await request.post(`/api/games/${game.id}/moves`,{data:{move:'c2c7',version:0,revision:game.revision,actor:'human'}})
  await expect.poll(async()=>(await(await request.get('/api/conversions')).json()).items.some((i:{id:string})=>i.id==='convert:'+game.id),{timeout:60000}).toBe(true)
  await page.goto('/?section=drill')
  await page.getByRole('tab',{name:'Converti il vantaggio'}).click()
  const tile=page.getByRole('button',{name:`Converti il vantaggio della partita #${game.number}`})
  await expect(tile).toContainText('finita patta')
  await page.screenshot({path:'test-results/conversion.png',fullPage:true})
  await tile.click()
  await expect(page.locator('[data-square="c2"]')).toHaveClass(/can-drag/)
  await page.locator('[data-square="c2"]').click();await page.locator('[data-square="c8"]').click()
  await expect(page.getByText('Vantaggio convertito.')).toBeVisible()
  await page.getByRole('button',{name:'Termina e valuta →'}).click()
  await expect(page.getByRole('button',{name:'Rigioca la posizione →'})).toBeVisible()
  await page.getByRole('button',{name:'Prossimo drill'}).click()
  await page.getByText('Già convertite (1)').click()
  await expect(tile).toContainText('✓ convertito')
})
