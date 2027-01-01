import React, { useEffect, useRef } from "react";
import * as echarts from "echarts";
import "assets/theme/wonderland";

interface Props {
  options: any;
  minHeight?: number;
}

const def = {
  title: {
    text: "折线图堆叠",
  },
  tooltip: {
    trigger: "axis",
  },
  legend: {
    data: ["邮件营销", "联盟广告", "视频广告", "直接访问", "搜索引擎"],
  },
  grid: {
    left: "3%",
    right: "4%",
    bottom: "3%",
    containLabel: true,
  },
  toolbox: {
    feature: {
      saveAsImage: {},
    },
  },
  xAxis: {
    type: "category",
    boundaryGap: false,
    data: ["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
  },
  yAxis: {
    type: "value",
  },
  series: [
    {
      name: "邮件营销",
      type: "line",
      stack: "总量",
      data: [120, 132, 101, 134, 90, 230, 210],
    },
    {
      name: "联盟广告",
      type: "line",
      stack: "总量",
      data: [220, 182, 191, 234, 290, 330, 310],
    },
    {
      name: "视频广告",
      type: "line",
      stack: "总量",
      data: [150, 232, 201, 154, 190, 330, 410],
    },
    {
      name: "直接访问",
      type: "line",
      stack: "总量",
      data: [320, 332, 301, 334, 390, 330, 320],
    },
    {
      name: "搜索引擎",
      type: "line",
      stack: "总量",
      data: [820, 932, 901, 934, 1290, 1330, 1320],
    },
  ],
};

/**
 * An echarts chart in the "westeros" theme. One chart per mounted component: it is disposed on
 * unmount and follows the size of its box (window resize, sidebar toggle). New options replace
 * the old ones completely.
 */
const GeneralChart = ({ options, minHeight }: Props) => {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const element = container.current!;
    const instance = echarts.init(element, "westeros");
    chart.current = instance;
    // jsdom (unit tests) has no ResizeObserver.
    const observer =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(() => {
            if (element.clientWidth !== instance.getWidth() || element.clientHeight !== instance.getHeight()) {
              instance.resize();
            }
          });
    observer?.observe(element);
    return () => {
      observer?.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, []);

  useEffect(() => {
    // Clear first, as before: the pages set their options many times while loading, and with
    // setOption(..., { notMerge: true }) echarts 6 sometimes ended without drawing the line.
    chart.current?.clear();
    chart.current?.setOption(options || def);
  }, [options]);

  return <div ref={container} style={{ width: "100%", minHeight: minHeight || 500 }}></div>;
};

export default GeneralChart;
