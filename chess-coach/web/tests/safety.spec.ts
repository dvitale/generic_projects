import {test,expect} from '@playwright/test'

const question={id:'q1',fen:'r1bqkbnr/pppp1ppp/2n5/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR w KQkq - 2 3',color:'w',move:'h5e5',label:'3. Qxe5+',afterFen:'r1bqkbnr/pppp1ppp/2n5/4Q3/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 0 3',replies:['c6e5','g8e7','f8e7','d8e7']}
const totals={answered:0,dangers:0,sound:0,punished:0,sensed:0,missed:0,trusted:0,false_alarm:0}

test('Is it safe: the answer comes from the server and a danger is punished on the board',async({page})=>{
  // The question is fixed; tests/test_safety.py covers how the server picks and judges it.
  await page.route('**/api/safety/summary',r=>r.fulfill({json:totals}))
  await page.route('**/api/safety/next',r=>r.fulfill({json:question}))
  const sent:unknown[]=[]
  await page.route('**/api/safety/q1/answer',r=>{sent.push(r.request().postDataJSON());return r.fulfill({json:{outcome:'punished',right:true,safe:false,before:'+0,30',after:'−8,00',reply:'Nxe5',replyScore:'−8,00',bestReply:'Nxe5',
    explanation:{motif:'hanging',title:'Pezzo in presa',text:'La donna in e5 è catturata dal cavallo.',better:'Stockfish preferisce Bc4: 3. Bc4.',focus:[],fen:question.fen,line:['h5e5','c6e5'],bestLine:['f1c4'],bestWins:false},gameId:'g',ply:4,number:7,summary:{...totals,answered:1,dangers:1,punished:1}}})})
  await page.goto('/?section=safety')
  await page.getByRole('button',{name:'Inizia →'}).click()
  await expect(page.getByRole('heading',{name:'Stai per giocare 3. Qxe5+. È sicura?'})).toBeVisible()
  await expect(page.locator('.analysis-arrow-shape[data-from="h5"][data-to="e5"]').first()).toBeAttached()
  await page.screenshot({path:'test-results/safety-question.png',fullPage:true})
  await page.getByRole('button',{name:'No, c’è una punizione'}).click()
  await page.getByRole('button',{name:'← Ci ripenso'}).click()
  await expect(page.locator('[data-square="h5"] img').first()).toBeVisible()
  await page.getByRole('button',{name:'No, c’è una punizione'}).click()
  await page.locator('[data-square="c6"]').first().click();await page.locator('[data-square="e5"]').first().click()
  await expect(page.getByRole('status').filter({hasText:'Nxe5 la punisce'})).toBeVisible()
  expect(sent).toEqual([{safe:false,reply:'c6e5'}])
  await expect(page.getByText('Stockfish preferisce Bc4: 3. Bc4.')).toBeVisible()
  await expect(page.getByText('mosse pericolose: 1/1 punite')).toBeVisible()
  await expect(page.getByRole('button',{name:'Rivedi nella partita #7'})).toBeVisible()
  await page.screenshot({path:'test-results/safety-answer.png',fullPage:true})
})

test('A false alarm on a trade counts the pieces given and taken',async({page})=>{
  await page.route('**/api/safety/summary',r=>r.fulfill({json:totals}))
  await page.route('**/api/safety/next',r=>r.fulfill({json:question}))
  const why='Nxe7 ha già preso un alfiere: è un cambio alla pari e dopo non perdi altro.'
  await page.route('**/api/safety/q1/answer',r=>r.fulfill({json:{outcome:'trusted',right:true,safe:true,before:'+0,30',after:'+0,30',reply:null,replyScore:null,bestReply:null,explanation:null,why,gameId:'g',ply:4,number:7,summary:totals}}))
  await page.goto('/?section=safety')
  await expect(page.getByText('Un cambio alla pari è sicuro se dopo non perdi altro')).toBeVisible()
  await page.getByRole('button',{name:'Inizia →'}).click()
  await page.getByRole('button',{name:'Sì, è sicura'}).click()
  await expect(page.getByText(why)).toBeVisible()
})
