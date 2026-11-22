import {test,expect} from '@playwright/test'

test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'})})

test('after the second wrong try the first hint comes by itself',async({page,request})=>{
  const game=await(await request.post('/api/games',{data:{elo:600,fen:'7k/8/5KQ1/8/8/3P4/8/8 w - - 0 1'}})).json()
  await request.post(`/api/games/${game.id}/moves`,{data:{move:'g6g8',version:0,revision:0,actor:'human'}})
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  await page.route('**/api/exercises',async route=>{
    const exercises=await(await route.fetch()).json()
    await route.fulfill({json:exercises.filter((ex:{gameId:string})=>ex.gameId===game.id)})
  })
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  const feedback=page.getByRole('region',{name:'Esito del puzzle'})
  const hints=page.getByRole('list',{name:'Indizi'})
  await page.locator('[data-square="g6"]').click()
  await page.locator('[data-square="g8"]').click()
  await expect(feedback).toContainText('prova un’altra mossa',{timeout:30000})
  // One wrong try: no hint unless asked.
  await expect(hints).toHaveCount(0)
  await expect(page.locator('.puzzle-auto-hint')).toHaveCount(0)
  await page.locator('[data-square="g6"]').click()
  await page.locator('[data-square="g8"]').click()
  await expect(page.locator('.puzzle-auto-hint')).toContainText('Secondo tentativo sbagliato',{timeout:30000})
  await expect(hints.getByRole('listitem')).toHaveCount(1)
  await expect(page.getByRole('button',{name:/Un altro indizio/})).toBeVisible()
})
