import {test,expect} from '@playwright/test'

// The serious game #268 before and after 10…Rg8, which joins the queen on the g file.
const beforeFen='rnb1k2r/ppp2nqp/3p1p2/4p3/2BPP2N/8/PPPQ1PPP/RN3RK1 b q - 4 10'
const question={id:'q1',beforeFen,fen:'rnb1k1r1/ppp2nqp/3p1p2/4p3/2BPP2N/8/PPPQ1PPP/RN3RK1 w q - 5 11',color:'w',move:'h8g8',label:'10… Rg8',pieces:['b1','a1','c4','d2','d4','e4','f1','f2','g2','h2','h4']}
const totals={answered:0,pressures:0,quiet:0,seen:0,partial:0,missed:0,calm:0,false_alarm:0}

test('What changed: the pieces under new pressure are tapped on the board, then the cost in the game is shown',async({page})=>{
  // The question is fixed; tests/test_pressure.py covers how the server picks and judges it.
  await page.route('**/api/pressure/summary',r=>r.fulfill({json:totals}))
  await page.route('**/api/pressure/next',r=>r.fulfill({json:question}))
  const sent:unknown[]=[]
  await page.route('**/api/pressure/q1/answer',r=>{sent.push(r.request().postDataJSON());return r.fulfill({json:{outcome:'seen',right:true,said:['g2'],targets:[{square:'g2',from:['g8'],text:'Pedone in g2 ← torre in g8 (dietro: donna in g7)'}],
    cost:{played:'11. Nf5',reply:'Qxg2#',before:'+4,23',after:'matto del Nero in 1',explanation:null},gameId:'g',ply:20,number:268,summary:{...totals,answered:1,pressures:1,seen:1}}})})
  await page.goto('/?section=pressure')
  await page.getByRole('button',{name:'Inizia →'}).click()
  await expect(page.getByRole('heading',{name:/10… Rg8\. Quali tuoi pezzi/})).toBeVisible()
  await expect(page.getByRole('button',{name:'Conferma'})).toBeDisabled()
  const tap=(square:string)=>page.locator(`[data-square="${square}"]`).first().click()
  await tap('g7')
  await expect(page.getByRole('button',{name:'Niente'})).toBeEnabled()
  await tap('h2');await tap('g2');await tap('h2')
  await expect(page.getByText('Scelti: g2.')).toBeVisible()
  await expect(page.getByRole('button',{name:'Niente'})).toBeDisabled()
  await page.screenshot({path:'test-results/pressure-question.png',fullPage:true})
  await page.getByRole('button',{name:'Conferma'}).click()
  await expect(page.getByRole('status').filter({hasText:'Visto tutto'})).toBeVisible()
  expect(sent).toEqual([{squares:['g2']}])
  await expect(page.locator('.analysis-arrow-shape[data-from="g8"][data-to="g2"]').first()).toBeAttached()
  await expect(page.getByText('In partita hai giocato 11. Nf5 e Qxg2# ti ha punito')).toBeVisible()
  await page.screenshot({path:'test-results/pressure-answer.png',fullPage:true})
})

test('the little used sections open from «Altri esercizi», on a phone too',async({page})=>{
  await page.goto('/?section=play')
  const nav=page.getByRole('navigation',{name:'Navigazione principale'}),group=nav.getByRole('button',{name:'Altri esercizi'})
  await expect(nav.getByRole('button',{name:'Problemi'})).toHaveCount(0)
  await group.click();await nav.getByRole('button',{name:'Problemi'}).click()
  await expect(page.getByRole('heading',{name:'Problemi da partite reali'})).toBeVisible()
  await expect(nav.getByRole('button',{name:'Problemi'})).toHaveClass(/active/)
  await page.setViewportSize({width:390,height:844})
  await page.goto('/?section=play')
  await expect(page.getByRole('region',{name:'Oggi'})).toBeVisible()
  await nav.getByRole('button',{name:'Altro',exact:true}).click();await group.click()
  await page.screenshot({path:'test-results/others-mobile.png'})
  await nav.getByRole('button',{name:'Studio'}).click()
  await expect(page.getByRole('heading',{name:'Studio',level:1})).toBeVisible()
  await page.goto('/?section=play')
  await expect(page.getByRole('region',{name:'Oggi'})).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.screenshot({path:'test-results/today-mobile.png'})
})
