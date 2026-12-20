// Only the pieces the dashboard draws; loaded on demand so charts never delay first paint.
import { BarChart, EffectScatterChart, HeatmapChart, LineChart, ScatterChart } from 'echarts/charts';
import { BrushComponent, DataZoomInsideComponent, GridComponent, LegendComponent, ToolboxComponent, TooltipComponent, VisualMapComponent } from 'echarts/components';
import { init, use as register } from 'echarts/core';
import { LabelLayout } from 'echarts/features';
import { CanvasRenderer } from 'echarts/renderers';

register([BarChart, EffectScatterChart, HeatmapChart, LineChart, ScatterChart, BrushComponent, DataZoomInsideComponent, GridComponent, LegendComponent, ToolboxComponent, TooltipComponent, VisualMapComponent, LabelLayout, CanvasRenderer]);

export { init };
