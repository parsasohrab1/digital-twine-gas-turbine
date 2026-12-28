import React from 'react';
import { Box } from '@mui/material';
import PageHeader from '../components/common/PageHeader';
import DigitalTwinExplodedPanel from '../components/3d/DigitalTwinExplodedPanel';

export default function DigitalTwinPage() {
  return (
    <Box sx={{ width: '100%' }}>
      <PageHeader
        title="Digital Twin | Exploded 3D Model"
        subtitle="Interactive gas turbine assembly connected to RUL, PDM, RTO and DVR services."
      />
      <DigitalTwinExplodedPanel />
    </Box>
  );
}
