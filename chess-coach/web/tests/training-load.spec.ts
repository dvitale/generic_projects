import {test,expect} from '@playwright/test'

test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'})})

test('the puzzle list says how many due reviews wait for the next days',async({page,request})=>{
  const game=await(await request.post('/api/games',{data:{elo:600,fen:'7k/8/5KQ1/8/8/8/2P5/8 w - - 0 1'}})).json()
  await request.post(`/api/games/${game.id}/moves`,{data:{move:'g6g8',version:0,revision:0,actor:'human'}})
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  await page.route('**/api/exercises',async route=>{
    const exercises=await(await route.fetch()).json()
    await route.fulfill({json:exercises.filter((ex:{gameId:string})=>ex.gameId===game.id)})
  })
  await page.route('**/api/profile',async route=>{await route.fulfill({json:{...await(await route.fetch()).json(),reviewsPostponed:4}})})
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  await page.getByText('Da ripassare',{exact:true}).click()
  await expect(page.locator('.puzzle-postponed')).toContainText('4 puzzle da ripassare rimandati: ne vedi al massimo 15 al giorno')
})

test('the blunder prevention names the positions trained in the puzzles',async({page})=>{
  await page.route('**/api/prevention',async route=>{
    const catalog=await(await route.fetch()).json()
    await route.fulfill({json:{...catalog,reach:{...catalog.reach,inPuzzles:2}}})
  })
  await page.goto('/')
  await page.getByRole('button',{name:'Blunder prevention'}).click()
  await page.getByText('Solo abbagli, non lacune').first().click()
  await expect(page.locator('.prevention-in-puzzles').first()).toContainText('Altre 2 posizioni sono già nei Puzzle')
})
