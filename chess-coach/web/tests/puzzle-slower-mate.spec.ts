import {test,expect} from '@playwright/test'

test.beforeEach(async({page})=>{
  await page.route('**/api/maia/predict',route=>{
    const positions=route.request().postDataJSON().positions
    return route.fulfill({json:{predictions:positions.map(()=>({moves:[{uci:'h6h7',san:'h7',probability:.9}],whiteExpectedScore:.9,whiteOutcome:{win:.9,draw:0,loss:.1}}))}})
  })
})
test.afterEach(async({page})=>{await page.unrouteAll({behavior:'ignoreErrors'})})

test('a rejected move that still mates says a quicker mate exists and shows its line up to the mate',async({page,request})=>{
  // Puzzle 78-34B: 34.h7 mates in 4, 34.Qg7# at once.
  const pgn='[FEN "1rq2k2/p4p2/4R2P/8/6Q1/8/PPP2PP1/3R2K1 w - - 0 34"]\n[SetUp "1"]\n\n34. h7 *'
  const game=await(await request.post('/api/import',{data:{pgn,color:'w'}})).json()
  const job=await(await request.post(`/api/games/${game.id}/analysis`,{data:{}})).json()
  await expect.poll(async()=>(await(await request.get('/api/jobs/'+job.jobId)).json()).status,{timeout:30000}).toBe('complete')
  const exercise=(await(await request.get('/api/exercises')).json()).find((ex:{gameId:string})=>ex.gameId===game.id)
  const earlier=await(await request.post(`/api/exercises/${exercise.id}/sessions`,{data:{}})).json()
  await request.post(`/api/exercises/${exercise.id}/attempts`,{data:{session_id:earlier.id,move:'h6h7',version:0}})
  await request.post(`/api/exercises/${exercise.id}/reveal`,{data:{session_id:earlier.id}})
  await page.route('**/api/exercises',async route=>{
    const exercises=await(await route.fetch()).json()
    await route.fulfill({json:exercises.filter((ex:{gameId:string})=>ex.gameId===game.id)})
  })
  await page.goto('/')
  await page.getByRole('button',{name:/^Puzzle/}).click()
  const feedback=page.getByRole('region',{name:'Esito del puzzle'})
  await expect(feedback).toContainText('Trova una buona mossa')
  await page.locator('[data-square="h6"]').click();await page.locator('[data-square="h7"]').click()
  const note=feedback.locator('.puzzle-repeated')
  await expect(note).toContainText('Dà matto anche questa, in 4 mosse, ma qui ce n’è uno più rapido',{timeout:30000})
  await expect(note.locator('summary')).toHaveText('Il matto in 4 con h7')
  await expect(note.locator('.variation')).toContainText('Qd8#')
  await expect(note).not.toContainText('confuta')
})
