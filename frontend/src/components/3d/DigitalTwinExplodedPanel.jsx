import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Alert, Box, Button, Card, CardContent, Chip, Divider, Grid, Slider, Stack, Typography } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import apiClient from '../../api/apiClient';
import ExplodedGasTurbineViewer from './ExplodedGasTurbineViewer';

const PARTS = [
  { id: 'inlet', label: 'ورودی هوا و IGV', signals: ['Pressure_In', 'Temperature_In'], rules: ['rule_pressure_in', 'rule_temperature_in'] },
  { id: 'compressor', label: 'کمپرسور', signals: ['Pressure_Out', 'Flow_Rate', 'Vibration'], rules: ['rule_flow_rate', 'rule_pressure_diff'] },
  { id: 'combustion', label: 'محفظه احتراق', signals: ['Temperature_Out'], rules: [] },
  { id: 'turbine', label: 'مراحل توربین', signals: ['Temperature_Out', 'Efficiency'], rules: ['rule_efficiency'] },
  { id: 'exhaust', label: 'اگزوز', signals: ['Temperature_Out'], rules: ['rule_temp_roc'] },
  { id: 'bearings', label: 'یاتاقان‌ها', signals: ['Vibration'], rules: ['rule_vibration', 'rule_vib_roc'] },
  { id: 'shaft', label: 'شفت اصلی', signals: ['Vibration'], rules: ['rule_vib_roc'] },
];
const FIELD_LABELS = {
  Pressure_In: ['فشار ورودی', 'bar'], Pressure_Out: ['فشار خروجی', 'bar'],
  Temperature_In: ['دمای ورودی', '°C'], Temperature_Out: ['دمای خروجی', '°C'],
  Flow_Rate: ['دبی جریان', ''], Vibration: ['ارتعاش', ''], Efficiency: ['بازده', '%'],
};
const feedText = (s) => ({ connected: 'متصل', loading: 'در حال دریافت', empty: 'بدون داده', unavailable: 'قطع / ناموجود' }[s] || 'نامشخص');
const feedColor = (s) => ({ connected: 'success', loading: 'info', empty: 'warning', unavailable: 'default' }[s] || 'default');

function deriveStates(record, rul) {
  const states = {};
  PARTS.forEach((part) => {
    const flags = part.rules.map((key) => record?.[key]).filter((value) => typeof value === 'boolean');
    if (flags.length) states[part.id] = { status: flags.every(Boolean) ? 'normal' : 'warning' };
  });
  if (record?.Gross_Error === true || record?.rule_violation_flag === true) {
    Object.keys(states).forEach((id) => { if (states[id].status === 'normal') states[id] = { status: 'warning' }; });
  }
  const bearing = rul?.recommendations?.find((item) => /bearing|یاتاقان/i.test(item.component || ''));
  if (bearing) states.bearings = { status: Number(rul.rul_value) < 10 ? 'critical' : 'warning' };
  return states;
}

export default function DigitalTwinExplodedPanel({ compact = false }) {
  const navigate = useNavigate();
  const [selected, setSelected] = useState('compressor');
  const [exploded, setExploded] = useState(0.72);
  const [rul, setRul] = useState(null);
  const [rto, setRto] = useState([]);
  const [dvr, setDvr] = useState(null);
  const [feeds, setFeeds] = useState({ rul: 'loading', rto: 'loading', dvr: 'loading' });
  const [updatedAt, setUpdatedAt] = useState(null);

  const refresh = useCallback(async () => {
    const results = await Promise.allSettled([
      apiClient.get('/predict/rul'),
      apiClient.get('/rto/efficiency_history'),
      apiClient.get('/data/dvr/latest', { params: { limit: 1 } }),
    ]);
    const [a, b, c] = results;
    setFeeds({
      rul: a.status === 'fulfilled' ? (a.value.data ? 'connected' : 'empty') : 'unavailable',
      rto: b.status === 'fulfilled' ? (b.value.data?.length ? 'connected' : 'empty') : 'unavailable',
      dvr: c.status === 'fulfilled' ? (c.value.data?.length ? 'connected' : 'empty') : 'unavailable',
    });
    if (a.status === 'fulfilled') setRul(a.value.data);
    if (b.status === 'fulfilled') setRto(b.value.data || []);
    if (c.status === 'fulfilled') setDvr(c.value.data?.[0] || null);
    setUpdatedAt(new Date());
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 30000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const componentStates = useMemo(() => deriveStates(dvr, rul), [dvr, rul]);
  const part = PARTS.find((item) => item.id === selected) || PARTS[1];
  const signals = part.signals.filter((field) => dvr?.[field] !== undefined && dvr?.[field] !== null);
  const efficiency = rto.length ? rto[rto.length - 1]?.efficiency : null;
  const bearingRecommendation = rul?.recommendations?.find((item) => /bearing|یاتاقان/i.test(item.component || ''));
  const selectedStatus = componentStates[selected]?.status || 'unknown';

  return (
    <Card sx={{ width: '100%', overflow: 'hidden', color: '#e8f0f6', background: 'linear-gradient(145deg,#101f2d,#09131d)', border: '1px solid #29465c', borderRadius: 3 }}>
      <CardContent sx={{ p: compact ? 2 : 3, '&:last-child': { pb: compact ? 2 : 3 } }}>
        <Stack direction={{ xs: 'column', sm: 'row' }} justifyContent="space-between" alignItems={{ xs: 'flex-start', sm: 'center' }} spacing={1} sx={{ mb: 2 }}>
          <Box>
            <Typography variant={compact ? 'h6' : 'h5'} fontWeight={800}>دوقلوی دیجیتال | نمای انفجاری توربین گاز</Typography>
            <Typography variant="caption" color="#91a9bc">مدل سه‌بعدی تعاملی · انتخاب قطعه، چرخش، بزرگ‌نمایی و جداسازی اجزا</Typography>
          </Box>
          <Stack direction="row" spacing={1}>
            <Chip size="small" label="Three.js / WebGL" variant="outlined" sx={{ color: '#8ce0d4', borderColor: '#287c78' }} />
            <Button size="small" variant="outlined" onClick={() => navigate('/3d-analysis')} sx={{ color: '#d7e8f4', borderColor: '#49677e' }}>نمای کامل</Button>
          </Stack>
        </Stack>

        <Grid container spacing={2}>
          <Grid item xs={12} lg={8}>
            <ExplodedGasTurbineViewer componentStates={componentStates} selectedComponent={selected} onComponentSelect={setSelected} exploded={exploded} height={compact ? 350 : 520} />
            <Stack direction="row" spacing={2} alignItems="center" sx={{ mt: 1.5, px: 1 }}>
              <Typography variant="caption" color="#9db2c3" sx={{ minWidth: 82 }}>میزان انفجار</Typography>
              <Slider size="small" min={0} max={1} step={0.01} value={exploded} onChange={(_, value) => setExploded(value)} sx={{ color: '#36b9a8' }} aria-label="Exploded view amount" />
              <Typography variant="caption" color="#d9e6ee" sx={{ minWidth: 36 }}>{Math.round(exploded * 100)}%</Typography>
            </Stack>
          </Grid>

          <Grid item xs={12} lg={4}>
            <Card sx={{ height: '100%', background: '#0b1925', border: '1px solid #29465c', color: '#e8f0f6' }}>
              <CardContent>
                <Typography variant="subtitle1" fontWeight={700} sx={{ mb: 1 }}>اتصال به ماژول‌های محصول</Typography>
                {[
                  ['RUL | عمر باقیمانده', feeds.rul, rul?.rul_value != null ? Number(rul.rul_value).toFixed(1) + ' روز' : '—', '/pdm'],
                  ['PDM | توصیه نگهداری', feeds.rul, bearingRecommendation?.action || ((rul?.recommendations?.length || 0) + ' توصیه ثبت‌شده'), '/pdm'],
                  ['RTO | بهینه‌سازی', feeds.rto, efficiency != null ? Number(efficiency).toFixed(1) + '% بازده' : '—', '/real-time-op'],
                  ['DVR | اعتبارسنجی', feeds.dvr, dvr ? (dvr.all_rules_pass === true ? 'قواعد تأیید شدند' : dvr.all_rules_pass === false ? 'مغایرت داده' : 'داده دریافت شد') : '—', '/dvr'],
                ].map(([label, status, value, path]) => (
                  <Box key={label} role="button" tabIndex={0} onClick={() => navigate(path)} onKeyDown={(event) => { if (event.key === 'Enter') navigate(path); }} sx={{ p: 1.2, mb: 1, borderRadius: 1.5, background: '#102333', border: '1px solid #203c50', cursor: 'pointer', '&:hover': { borderColor: '#36b9a8' } }}>
                    <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1}>
                      <Typography variant="body2" fontWeight={700}>{label}</Typography>
                      <Chip size="small" color={feedColor(status)} label={feedText(status)} />
                    </Stack>
                    <Typography variant="caption" color="#9db4c5" sx={{ display: 'block', mt: 0.6 }}>{value}</Typography>
                  </Box>
                ))}

                <Divider sx={{ borderColor: '#29465c', my: 2 }} />
                <Typography variant="subtitle2" fontWeight={700}>قطعه انتخاب‌شده</Typography>
                <Typography variant="body2" color="#36c4b2" sx={{ mt: 0.5 }}>{part.label}</Typography>
                <Chip size="small" sx={{ mt: 1 }} color={selectedStatus === 'critical' ? 'error' : selectedStatus === 'warning' ? 'warning' : selectedStatus === 'normal' ? 'success' : 'default'} label={selectedStatus === 'unknown' ? 'داده کافی نیست' : selectedStatus === 'normal' ? 'عادی طبق DVR' : selectedStatus === 'warning' ? 'هشدار طبق داده/قواعد' : 'اولویت بالا طبق RUL'} />
                <Stack spacing={0.7} sx={{ mt: 1.5 }}>
                  {signals.length ? signals.map((field) => (
                    <Stack key={field} direction="row" justifyContent="space-between">
                      <Typography variant="caption" color="#91a9bc">{FIELD_LABELS[field]?.[0] || field}</Typography>
                      <Typography variant="caption" color="#e8f0f6" fontWeight={700}>{Number(dvr[field]).toFixed(2)} {FIELD_LABELS[field]?.[1] || ''}</Typography>
                    </Stack>
                  )) : <Typography variant="caption" color="#91a9bc">برای این قطعه هنوز سیگنال متناظر در آخرین رکورد DVR موجود نیست.</Typography>}
                </Stack>
                {rul?.prediction_time && <Typography variant="caption" color="#71899c" sx={{ display: 'block', mt: 1.5 }}>زمان پیش‌بینی RUL: {new Date(rul.prediction_time).toLocaleString()}</Typography>}
                {updatedAt && <Typography variant="caption" color="#71899c" sx={{ display: 'block', mt: 0.5 }}>آخرین به‌روزرسانی: {updatedAt.toLocaleTimeString()}</Typography>}
                <Button fullWidth size="small" onClick={refresh} sx={{ mt: 1.5, color: '#65d2c3', borderColor: '#287c78' }} variant="outlined">به‌روزرسانی داده‌ها</Button>
              </CardContent>
            </Card>
          </Grid>
        </Grid>

        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap" sx={{ mt: 2 }}>
          {PARTS.map((item) => <Chip key={item.id} clickable onClick={() => setSelected(item.id)} variant={selected === item.id ? 'filled' : 'outlined'} label={item.label} sx={{ color: selected === item.id ? '#07151f' : '#b6c8d6', borderColor: '#49677e', backgroundColor: selected === item.id ? '#48c5b3' : 'transparent' }} />)}
        </Stack>
        <Alert severity="info" sx={{ mt: 2, background: '#102638', color: '#b9d8e8', border: '1px solid #244b63' }}>
          وضعیت قطعات فقط از رکوردهای واقعی DVR و توصیه‌های RUL نمایش داده می‌شود. در نبود داده، وضعیت «نامشخص» است؛ تله‌متری ساختگی به‌عنوان داده زنده نمایش داده نمی‌شود.
        </Alert>
      </CardContent>
    </Card>
  );
}
