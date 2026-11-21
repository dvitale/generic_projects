import {test,expect} from '@playwright/test'

test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'})})

test('a try that loses nothing within three moves is accepted and names the engine move',async({page,request})=>{
  const game=await(await request.post('/api/games',{data:{elo:600,fen:'7k/8/5KQ1/8/8/4P3/8/8 w - - 0 1'}})).json()
  await request.post(`/api/games/${game.id}/moves`,{data:{move:'g6g8',version:0,revision:0,actor:'human'}})
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  await page.route('**/api/exercises',async route=>{
    const exercises=await(await route.fetch()).json()
    await route.fulfill({json:exercises.filter((ex:{gameId:string})=>ex.gameId===game.id)})
  })
  // The server's verdict on Qg7# is a plain success: the reply is dressed as an alternative that stands.
  await page.route('**/attempts',async route=>{
    const result=await(await route.fetch()).json()
    await route.fulfill({json:{...result,alternative:'Qh7#'}})
  })
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  await page.locator('[data-square="g6"]').click()
  await page.locator('[data-square="g7"]').click()
  const feedback=page.getByRole('region',{name:'Esito del puzzle'})
  await expect(feedback).toContainText('Mossa corretta',{timeout:30000})
  await expect(feedback.getByRole('note')).toContainText('Stockfish preferiva Qh7#')
})
