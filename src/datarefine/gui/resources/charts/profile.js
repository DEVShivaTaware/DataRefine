"use strict";
// Only validated aggregate arrays reach this renderer. No HTML tooltips or bridge.
function profilePlot(plot, model, animate) {
  const {kind, rows, base} = model;
  const muted = "#B0BDD3", ink = "#F4F6FF", aqua = "#22D3EE", violet = "#969BFF";
  const fmt = n => n.toLocaleString("en-US", {maximumFractionDigits: 5});
  const price = n => model.sterling ? "£"+fmt(n) : fmt(n);
  const amount = s => (s.startsWith("-")?"-£":"£")+s.replace("-","").replace(/\B(?=(\d{3})+\.)/g,",");
  const pct = n => !base ? "Undefined" : n && n/base < .0001 ? "<0.01%" : (100*n/base).toFixed(2)+"%";
  const line = {lineStyle:{color:"#2B3851"}};
  const value = {type:"value", splitLine:line, axisLabel:{color:muted,
    formatter:n=>Intl.NumberFormat("en",{notation:appearance.compact?"compact":"standard"}).format(n)}};
  const category = data => ({type:"category",data,axisTick:{show:false},
    axisLabel:{color:muted,hideOverlap:true},axisLine:line});
  const bar = data => ({type:"bar", data, barMaxWidth:23,itemStyle:{borderRadius:4}});
  const options = {
    animation:animate,animationDuration:kind==="heat"?550:kind==="area"?1150:820,
    animationDurationUpdate:animate?580:0,animationEasing:"cubicOut",
    color:[violet,aqua,"#FBBF24"],textStyle:{fontFamily:"Segoe UI",color:ink},
    tooltip:{renderMode:"richText",confine:true},grid:{left:55,right:30,top:22,bottom:38},
    series:[]
  };
  const tip = text => {options.tooltip.formatter = p => text(p.dataIndex);};
  if (kind==="ring") {
    options.legend={bottom:0,type:"scroll",pageTextStyle:{color:ink},textStyle:{color:ink}};
    options.color=[violet,aqua,"#FBBF24","#F486A1","#67E8AF","#739BEF","#BDD3EE"];
    options.series=[{type:"pie",radius:["46%","73%"],center:["50%","44%"],label:{show:false},
      data:rows.map(([name,v])=>({name,value:v}))}];
    options.title={text:fmt(base),subtext:model.population||"All lines",left:"center",top:"33%",
      textStyle:{color:ink,fontSize:20},subtextStyle:{color:muted}};
    tip(i=>rows[i][0]+"    "+fmt(rows[i][1])+"    "+pct(rows[i][1]));
  } else if (kind==="fall") {
    const [before,recovered,left]=rows;
    options.xAxis=category(["Original blanks","Recovered","Unresolved"]);
    options.yAxis=value;
    options.series=[{...bar([0,left,0]),stack:"total",silent:true,itemStyle:{color:"transparent"}},
      {...bar([before,{value:recovered,itemStyle:{color:aqua}},left]),stack:"total",barMaxWidth:92,
      label:{show:true,color:ink,position:"top",formatter:p=>(p.dataIndex===1?"−":"")+fmt(p.value)}}];
    tip(i=>["Original blanks","Recovered","Unresolved"][i]+"    "+fmt(rows[i]));
  } else if (["grouped","amounts","split"].includes(kind)) {
    const stacked=kind==="split", exact=kind==="amounts";
    const names=model.legends||(stacked?["Flagged","Clear"]:["Raw","Processed"]);
    options.grid={top:exact?10:40,bottom:35,left:exact?96:145,right:exact?142:85};
    options.xAxis=value;
    options.yAxis={...category(rows.map(r=>r[0])),inverse:true};
    if(exact)options.xAxis={...value,axisLabel:{color:muted,formatter:n=>"£"+Intl.NumberFormat("en",{notation:appearance.compact?"compact":"standard"}).format(n)}};
    if(!exact)options.legend={top:0,bottom:"auto",textStyle:{color:ink}};
    options.series=(exact?["Signed"]:names).map((name,j)=>({
      ...bar(rows.map(r=>stacked&&j?base-r[1]:Number(r[j+1]))),name,stack:stacked?"lines":undefined,
      label:{show:!stacked,color:ink,position:"right",formatter:p=>exact?amount(rows[p.dataIndex][1]):fmt(p.value)}
    }));
    options.tooltip.formatter=p=>p.seriesName+"    "+(exact?amount(rows[p.dataIndex][1]):fmt(p.value));
  } else if (kind==="bars" || kind==="stack") {
    const counts=rows.map(r=>r[1]);
    options.grid={left:plot.getWidth()<500?112:152,right:kind==="stack"?30:128,top:12,bottom:32};
    options.yAxis={...category(rows.map(r=>r[0])),inverse:true,
      axisLabel:{color:muted,width:options.grid.left-14,overflow:"truncate",interval:0}};
    options.xAxis=value;
    options.series=[{...bar(counts),label:{show:kind==="bars",color:ink,position:"right",
      formatter:p=>fmt(p.value)+(base?"   "+pct(p.value):"")}}];
    tip(i=>rows[i][0]+"    "+fmt(counts[i])+(base?"   "+pct(counts[i]):""));
    if(kind==="stack"){
      options.grid.top=38;
      options.legend={top:0,bottom:"auto",textStyle:{color:ink}};
      options.series=[{...bar(counts),stack:"lines",name:"Missing"},
        {...bar(counts.map(v=>base-v)),stack:"lines",name:"Present"}];
      options.tooltip.trigger="axis";
      options.tooltip.formatter=p=>{
        const i=p[0].dataIndex, v=counts[i];
        const hint = i===6 ? "\nAnonymous lines still support product analysis." :
          i===2 ? "\nMissing descriptions limit text analysis." : "";
        return rows[i][0]+"\nMissing   "+fmt(v)+"   "+pct(v)+"\nPresent   "+fmt(base-v)+"   "+pct(base-v)+hint;
      };
    }
  } else if(kind==="heat"){
    options.grid={top:15,left:146,right:22,bottom:42};
    options.xAxis={...category(["Customer ID present","Customer ID blank"]),splitArea:{show:true}};
    options.yAxis={...category(["Description present","Description blank"]),inverse:true};
    options.visualMap={show:false,min:0,max:Math.max(...rows),inRange:{color:["#283450","#484FA7","#187381"]}};
    options.series=[{type:"heatmap",data:rows.map((v,i)=>[i%2,Math.floor(i/2),v]),
      label:{show:true,color:ink,fontSize:14,formatter:p=>fmt(p.value[2])+"\n"+pct(p.value[2])},
      itemStyle:{borderWidth:4,borderColor:"#151D2E",borderRadius:8}}];
    tip(i=>fmt(rows[i])+" of "+fmt(base)+" raw lines");
  } else if(kind==="donut"){
    options.legend={bottom:0,textStyle:{color:ink}};
    options.series=[{type:"pie",radius:["48%","73%"],center:["50%","45%"],
      label:{show:false},itemStyle:{borderWidth:3,borderColor:"#151D2E"},
      data:rows.map(([name,v])=>({name,value:v}))}];
    options.title={text:(100*rows[1][1]/base).toFixed(2)+"%",subtext:"Exact repeats",left:"center",
      top:"35%",textStyle:{color:ink,fontSize:23},subtextStyle:{color:muted}};
    tip(i=>rows[i][0]+"   "+fmt(rows[i][1])+"   "+pct(rows[i][1]));
  } else if(kind==="box"){
    const [lo,hi]=model.fences;
    options.grid={left:36,right:36,top:60,bottom:46};
    options.xAxis={...value,min:lo-(hi-lo)*.14,max:hi+(hi-lo)*.14,axisLabel:{color:muted,formatter:price,hideOverlap:true}};
    options.yAxis=category([""]);
    options.series=[{type:"boxplot",layout:"horizontal",data:[rows],boxWidth:[46,80],
      itemStyle:{color:"#424B99",borderColor:aqua,borderWidth:2},
      markLine:{symbol:"none",lineStyle:{color:"#FBBF24",type:"dashed"},
        label:{color:"#FBBF24",formatter:p=>"Fence "+price(p.value)},data:[{xAxis:lo},{xAxis:hi}]}}];
    tip(()=>["Low whisker","Q1","Median","Q3","High whisker"].map((s,i)=>s+"   "+price(rows[i])).join("\n"));
  } else if(kind==="hist"){
    const {counts,edges}=model.modes[model.scale];
    const edge=model.scale===0?fmt:price;
    const scale=model.scale===0?(model.sterling?"Signed ln of GBP":"Signed ln"):"Linear";
    const end=counts.length-1;
    const caption=(a,b)=>{
      const shown=counts.slice(a,b+1).reduce((x,y)=>x+y,0);
      return scale+"   ["+edge(edges[a])+", "+edge(edges[b+1])+(b===end?"]":")")+
        "    •    "+fmt(shown)+" shown    •    "+fmt(base-shown)+" excluded";
    };
    options.title={text:caption(0,end),left:"center",textStyle:{color:muted,fontSize:12}};
    options.grid={left:58,right:25,top:45,bottom:78};
    options.xAxis=category(edges.slice(0,-1).map(edge));
    options.yAxis=value;
    options.dataZoom=[{type:"inside",filterMode:"none"},{type:"slider",height:18,bottom:8,filterMode:"none",textStyle:{color:ink}}];
    options.series=[{...bar(counts),barCategoryGap:"3%",barMaxWidth:500}];
    options.tooltip.trigger="axis";
    options.tooltip.formatter=p=>{
      const i=p[0].dataIndex;
      return scale+" ["+edge(edges[i])+", "+edge(edges[i+1])+(i===end?"]":")")+"\n"+fmt(counts[i])+" lines   "+pct(counts[i]);
    };
    plot.on("datazoom",()=>{
      const z=plot.getOption().dataZoom[0];
      present(plot,{title:{text:caption(Math.round(z.start*end/100),Math.round(z.end*end/100))}});
    });
  } else if(kind==="hour" || kind==="area"){
    options.xAxis=category(rows.map(([k],i)=>k+(kind==="area" && (!i||i===rows.length-1)?"*":"")));
    options.yAxis=value;
    const data=rows.map(r=>r[1]);
    options.series=[kind==="hour"?bar(data):{type:"line",data,areaStyle:{opacity:.15},symbolSize:6,lineStyle:{width:3}}];
    options.tooltip.trigger="axis";
    options.tooltip.formatter=p=>p[0].axisValue+"    "+fmt(p[0].value)+" lines";
  } else throw Error("Unknown plot");
  present(plot,options,{notMerge:true});
}

