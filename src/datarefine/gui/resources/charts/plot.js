"use strict";
const host = document.querySelector("main");
let chart;
let appearance = {light:false,contrast:false,accessible:false,legends:true,tips:true,animation:true,compact:true};
let restoring;
window.applyPreferences = next => {
  if (!chart || JSON.stringify(next)===JSON.stringify(appearance)) return;
  restoring=chart.getOption();
  appearance=next;
  try {draw();} finally {restoring=null;}
};
function present(instance, options, flags) {
  const {light,contrast,accessible,legends,tips}=appearance;
  const fg=light?(contrast?"#000":"#172440"):(contrast?"#fff":"#F4F6FF");
  const bg=light?"#fff":"#151D2E";
  const grid=contrast?fg:light?"#BECDE3":"#334363";
  const violet=accessible?(light?"#0068AC":"#56B4E9"):light?"#5247C7":"#969BFF";
  const aqua=accessible?(light?"#A74800":"#E69F00"):light?"#00747C":"#22D3EE";
  const colors={"#F4F6FF":fg,"#B0BDD3":contrast?fg:light?"#42516A":"#B0BDD3",
    "#2B3851":grid,"#29334A":grid,"#364362":grid,"#9196FF":violet,"#959CFF":violet,
    "#969BFF":violet,"#22D3EE":aqua,"#FBBF24":accessible?"#009E73":light?"#966000":"#FBBF24"};
  function paint(value,key) {
    if (typeof value==="string" && /color$/i.test(key)) return colors[value]||value;
    if (value && typeof value==="object") {
      for (const child of Object.keys(value))
        value[child]=paint(value[child],Array.isArray(value)?key:child);
    }
    return value;
  }
  if(options.series){
    paint(options,"");
    host.style.background=options.backgroundColor=bg;
    options.aria={enabled:true,decal:{show:accessible}};
    if(options.tooltip)Object.assign(options.tooltip,{show:tips,backgroundColor:bg,borderColor:grid,textStyle:{color:fg}});
    if(options.legend)options.legend.show=legends;
    if(restoring){
      options.animation=false;
      if(options.legend && restoring.legend?.[0])options.legend.selected=restoring.legend[0].selected;
      options.dataZoom?.forEach((z,i)=>{
        const old=restoring.dataZoom?.[i];
        if(old)Object.assign(z,{start:old.start,end:old.end});
      });
    }
  }
  instance.setOption(options,flags);
}
function draw() {
  document.title = "Rendering";
  const rows = JSON.parse(decodeURIComponent(location.hash.slice(2)));
  const animate = appearance.animation && location.hash[1] === "1";
  const initial = !chart;
  if (initial) host.textContent = "";
  chart ??= echarts.init(host, null, {renderer: "canvas"});
  const ink = "#B0BDD3";
  chart.off("finished");
  chart.on("finished", () => { document.title = animate ? "Rendered" : "Static"; });
  if (!Array.isArray(rows)) {
    chart.off("datazoom");
    chart.off("finished");
    chart.on("finished", () => {document.title = "Profile " + rows.serial;});
    if (rows.generic) genericPlot(chart,rows,animate);
    else if (rows.business) businessPlot(chart, rows, animate);
    else profilePlot(chart, rows, animate);
  } else present(chart,{
    animation: animate, animationDuration: 1150, animationDurationUpdate: animate ? 760 : 0, animationEasing: "cubicOut",
    color: ["#9196FF", "#22D3EE", "#FBBF24"],
    textStyle: {fontFamily: "Segoe UI", color: ink},
    legend: {left: 12, top: 4, textStyle: {color: "#F4F6FF"}, itemGap: 26},
    tooltip: {trigger: "axis", valueFormatter: v => v.toLocaleString("en-GB", {style:"currency",currency:"GBP",minimumFractionDigits:3,maximumFractionDigits:3}), renderMode: "richText", confine: true},
    grid: {left: 68, right: 38, top: 62, bottom: 78},
    xAxis: {type: "category", data: rows.map((r,i) => r[0]+(i===0 || i===rows.length-1 ? "*" : "")), axisLabel: {color: ink, hideOverlap: true}},
    yAxis: {type: "value", splitLine: {lineStyle: {color: "#2B3851"}},
      axisLabel: {color: ink, formatter: n => "£"+Intl.NumberFormat("en",{notation:appearance.compact?"compact":"standard"}).format(n)}},
    dataZoom: [{type: "inside"}, {type:"slider", height: 18, bottom: 9,
      borderColor:"#364362", textStyle:{color:ink}, brushSelect:false}],
    series: [
      {name:"Gross (£)", type:"bar", animationDuration:animate?850:0, barMaxWidth:32, itemStyle:{borderRadius:[4,4,0,0]}, data:rows.map(r=>r[1])},
      {name:"Net (£)", type:"line", symbolSize:6, lineStyle:{width:3}, data:rows.map(r=>r[2])},
      {name:"Cancellation (£)", type:"line", symbolSize:4, data:rows.map(r=>+(r[1]-r[2]).toFixed(3))}
    ]
  });
  if (!animate && Array.isArray(rows)) document.title = "Static";
  if (initial) new ResizeObserver(() => {
    if (host.clientWidth !== chart.getWidth() || host.clientHeight !== chart.getHeight())
      chart.resize();
  }).observe(host);
}
window.onhashchange = () => {try {draw();} catch {document.title='Failed';}};
try { draw(); } catch { host.textContent = "Chart unavailable"; document.title = "Failed"; }

function genericPlot(instance,d,animate) {
  const heat=d.kind==="heatmap",scatter=d.kind==="scatter";
  const axis={axisLabel:{color:"#B0BDD3",hideOverlap:true,overflow:"truncate",width:95},splitLine:{lineStyle:{color:"#2B3851"}}};
  const categories={...axis,type:"category",data:d.labels};
  const number={...axis,type:"value",scale:scatter||d.kind==="boxplot"};
  present(instance,{
    color:["#9196FF","#22D3EE"],animation:animate,animationDuration:animate?650:0,animationDurationUpdate:animate?430:0,
    grid:{top:22,left:24,right:34,bottom:24,containLabel:true},
    tooltip:{renderMode:"richText",confine:true},
    xAxis:scatter?number:categories,yAxis:heat?categories:number,
    visualMap:heat?{show:false,min:-1,max:1,inRange:{color:["#E76D84","#343D62","#147F88"]}}:undefined,
    series:[{type:d.kind,data:d.values,barMaxWidth:65,itemStyle:{borderRadius:4},areaStyle:d.kind==="line"?{opacity:.14}:undefined,
      label:heat?{show:true,color:"#fff",formatter:p=>p.data[2].toFixed(3)}:undefined}]
  },true);
}
