"use strict";
// The page passes a bounded JSON value, never markup or executable code.
function businessPlot(plot,m,animate) {
  const {kind,rows}=m, ink="#F4F6FF", muted="#B0BDD3", purple="#959CFF",
        cyan="#22D3EE", coral="#FB8790", green="#38D6A6";
  const compact=n=>Intl.NumberFormat("en",{notation:appearance.compact?"compact":"standard",maximumFractionDigits:1}).format(n);
  const cash=s=>(String(s).startsWith("-")?"-£":"£")+String(s).replace("-","").split(".")[0]
    .replace(/\B(?=(\d{3})+(?!\d))/g,",")+"."+(String(s).split(".")[1]||"").padEnd(3,"0");
  const axis={type:"value",axisLabel:{color:muted,hideOverlap:true,formatter:v=>"£"+compact(v)},
    splitLine:{lineStyle:{color:"#29334A"}}};
  const names=data=>({type:"category",data,axisTick:{show:false},axisLabel:{color:muted,hideOverlap:true}});
  const bar=(name,data,color)=>({name,data,type:"bar",barMaxWidth:28,itemStyle:{color,borderRadius:3}});
  const o={animation:animate,animationDuration:animate?840:0,animationDurationUpdate:animate?450:0,
    animationEasing:"cubicOut",textStyle:{color:muted,fontFamily:"Segoe UI"},
    grid:{left:68,top:44,right:32,bottom:38},color:[purple,cyan,"#FBBF24",coral,green,"#C084FC","#71AEFA"],
    tooltip:{renderMode:"richText",confine:true,trigger:"axis"},
    legend:{top:0,left:0,type:"scroll",textStyle:{color:ink},pageTextStyle:{color:muted}}};
  const zoom=(vertical=false,end=100)=>{
    const target=vertical?{yAxisIndex:0}:{xAxisIndex:0};
    o.dataZoom=[{type:"inside",...target,end},{...target,type:"slider",end,
      ...(vertical?{width:13,right:2}:{height:15,bottom:4}),textStyle:{color:muted},brushSelect:false}];
    if(!vertical)o.grid.bottom=62;
  };
  if(kind==="combo"||kind==="growth"){
    o.xAxis=names(m.labels);o.yAxis=axis;zoom();
    if(kind==="combo"){
      o.series=[bar("Gross",rows.map(r=>+r[0]),purple),bar("Cancellation",rows.map(r=>+r[1]),coral),
        {type:"line",name:"Net",data:rows.map(r=>+r[2]),symbolSize:5,itemStyle:{color:cyan},lineStyle:{width:3}}];
      o.tooltip.formatter=a=>a[0].axisValue+"  ·  GBP\n"+a.map(p=>p.seriesName+"    "+cash(rows[p.dataIndex][p.seriesIndex])).join("\n");
    } else {
      axis.axisLabel.formatter=v=>v+"%";
      o.series=[bar("Gross growth · positive / negative",rows.map(v=>v===null?null:
        {value:+v,itemStyle:{color:+v<0?coral:green}}),green)];
      o.tooltip.formatter=a=>a.length?a[0].axisValue+"    "+(rows[a[0].dataIndex]===null?"Unavailable":(+a[0].value).toFixed(2)+"%"):"Unavailable";
    }
  } else if(kind==="bridge"){
    const values=rows.map(Number), [gross,delta,net,other,signed]=values;
    o.grid.top=30;o.xAxis=names(["Gross","Cancel","Net","Other","Signed"]);o.yAxis=axis;
    o.legend.show=false;
    o.series=[{...bar("",[0,Math.min(gross,net),0,Math.min(net,signed),0],"transparent"),stack:"sum",silent:true},
      {...bar("GBP",values.map((v,i)=>({value:i===1||i===3?Math.abs(v):v,itemStyle:{color:[purple,coral,cyan,other<0?coral:green,purple][i]}})),purple),
       stack:"sum",barMaxWidth:84,label:{show:true,position:"top",color:ink,formatter:p=>"£"+compact(values[p.dataIndex])}}];
    o.tooltip.formatter=a=>a[0].axisValue+"    "+cash(rows[a[0].dataIndex]);
  } else if(kind==="rank"){
    o.grid={left:128,right:126,top:12,bottom:32};o.legend.show=false;
    o.yAxis={...names(rows.map(r=>r[0])),inverse:true,
      axisLabel:{color:ink,width:108,overflow:"truncate",interval:0}};
    o.xAxis=axis;
    if(m.percent)axis.axisLabel.formatter=v=>v+"%";
    if(rows.length>10)zoom(true,49);
    o.series=[{...bar(m.label,rows.map(([name,n])=>({name,value:+n,itemStyle:{color:+n<0?coral:purple}})),purple),
      label:{show:true,position:"right",color:ink,formatter:p=>rows[p.dataIndex][2]}}];
    o.tooltip.formatter=a=>a[0].axisValue+"\n"+m.label+"    "+rows[a[0].dataIndex][2];
  } else if(kind==="pareto"){
    o.xAxis={...axis,min:1,max:rows.at(-1)[0],name:"Product rank",nameLocation:"middle",nameGap:31,
      axisLabel:{color:muted,formatter:v=>v.toLocaleString("en")}};
    o.yAxis={...axis,max:100,axisLabel:{color:muted,formatter:v=>v+"%"}};
    o.grid.right=45;zoom();o.grid.bottom=78;
    o.series=[{name:"Cumulative gross share",type:"line",showSymbol:false,
      data:rows.map(r=>[r[0],+r[1]]),areaStyle:{opacity:.14},lineStyle:{width:3},
      markLine:{symbol:"none",label:{show:false},lineStyle:{color:cyan,type:"dashed"},data:m.cuts.map(x=>({xAxis:x}))},
      markPoint:{symbol:"circle",symbolSize:9,itemStyle:{color:cyan},
        data:m.cuts.map((x,i)=>({coord:[x,+rows.find(r=>r[0]===x)[1]],label:{show:true,color:ink,
          position:i===2?"right":"bottom",formatter:[50,80,90][i]+"% · "+x.toLocaleString("en")}}))}}];
    o.tooltip.formatter=a=>{if(!a.length)return "";const r=rows[a[0].dataIndex];return "Rank "+r[0]+"   ·   "+r[2]+"\nCumulative    "+(+r[1]).toFixed(3)+"%";};
  } else if(kind==="share"){
    const total=rows.reduce((n,r)=>n+Number(r[1]),0);
    const amount=v=>m.people?Number(v).toLocaleString("en"):cash(v);
    o.legend={...o.legend,top:"auto",bottom:0,left:"center"};
    o.tooltip={...o.tooltip,trigger:"item",formatter:p=>p.name+"\n"+amount(rows[p.dataIndex][1])+"    "+p.percent+"%"};
    o.title={text:m.people?amount(total):"£"+compact(total),subtext:m.people?"Buyers":"Gross GBP",
      left:"center",top:"33%",textStyle:{color:ink,fontSize:19},subtextStyle:{color:muted}};
    o.series=[{type:"pie",center:["50%","43%"],radius:["46%","74%"],avoidLabelOverlap:true,
      label:{show:plot.getWidth()>550,color:ink,formatter:p=>p.percent<2?"":p.name+"   "+p.percent+"%"},labelLayout:{hideOverlap:true},data:rows.map(([name,n])=>({name,value:+n}))}];
  } else throw Error("Unknown retail chart");
  const replace=plot.businessKind!==kind || m.reset;
  plot.businessKind=kind;
  present(plot,o,{notMerge:replace,replaceMerge:["series","dataZoom"]});
}

