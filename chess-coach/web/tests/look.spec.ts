import {test,expect,type Page} from '@playwright/test'

const style=(page:Page,selector:string,name:string)=>page.locator(selector).first().evaluate((e,n)=>getComputedStyle(e).getPropertyValue(n),name)
const luminance=(rgb:string)=>{const [r,g,b]=rgb.match(/[\d.]+/g)!.map(Number).map(v=>{const c=v/255;return c<=.03928?c/12.92:((c+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b}
const contrast=(a:string,b:string)=>{const [x,y]=[luminance(a),luminance(b)].sort((m,n)=>n-m);return (x+.05)/(y+.05)}

test('the soft look lowers the whites, keeps the text readable and is remembered',async({page})=>{
  await page.goto('/?section=play')
  await expect(page.locator('html')).toHaveAttribute('data-look','light')
  expect(await style(page,'.panel','background-color')).toBe('rgb(255, 255, 255)')
  await page.getByRole('button',{name:'Impostazioni della scacchiera'}).click()
  await page.getByRole('button',{name:'Riposante'}).click()
  await expect(page.getByRole('button',{name:'Riposante'})).toHaveAttribute('aria-pressed','true')
  await page.screenshot({path:'test-results/look-soft-play.png'})
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-look','soft')
  const surface=await style(page,'.panel','background-color')
  expect(luminance(surface)).toBeLessThan(.85)
  // Every text colour on both grounds, 4.5 being the readable minimum for small text.
  const colours=await page.evaluate(()=>{const probe=document.body.appendChild(document.createElement('i')),read=(v:string)=>{probe.style.color=`var(${v})`;return getComputedStyle(probe).color}
    const pairs=[...['--text','--text-2','--muted','--accent','--success','--inaccuracy','--error','--info'].flatMap(t=>['--surface','--surface-2','--bg'].map(g=>[t,g])),['--success','--success-bg'],['--inaccuracy','--inaccuracy-bg'],['--error','--error-bg'],['--info','--info-bg'],['--accent-ink','--accent-soft']]
    return pairs.map(([t,g])=>[t,g,read(t),read(g)])})
  for(const [text,ground,a,b] of colours)expect(contrast(a,b),`${text} on ${ground}`).toBeGreaterThanOrEqual(4.5)
  await page.goto('/?section=schedule');await page.waitForTimeout(500);await page.screenshot({path:'test-results/look-soft-today.png'})
})
