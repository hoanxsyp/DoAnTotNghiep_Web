import { Box, Typography } from '@mui/material';
import HomeOutlinedIcon from '@mui/icons-material/HomeOutlined';
import { Link as RouterLink } from 'react-router-dom';
import { PUBLIC_HOME_PATH } from '@/routes/roleNavigation';

export default function BrandLink({ onClick, sx = {} }) {
  return (
    <Box
      component={RouterLink}
      to={PUBLIC_HOME_PATH}
      onClick={onClick}
      aria-label="Webtro — Về trang chủ"
      sx={[
        {
          display: 'inline-flex', alignItems: 'center', gap: 1, textDecoration: 'none',
          color: 'text.primary', flexShrink: 0, width: 'fit-content', borderRadius: 1,
          '&:focus-visible': { outline: '2px solid', outlineColor: 'primary.main', outlineOffset: 4 },
        },
        sx,
      ]}
    >
      <Box sx={{
        display: 'grid', placeItems: 'center', width: 34, height: 34,
        bgcolor: 'primary.main', color: 'primary.contrastText', borderRadius: 1,
      }}>
        <HomeOutlinedIcon fontSize="small" />
      </Box>
      <Typography component="span" sx={{ fontSize: { xs: '1.05rem', sm: '1.2rem' }, fontWeight: 700, letterSpacing: '-.055em' }}>
        Webtro
      </Typography>
    </Box>
  );
}
