<?php
declare(strict_types=1);

/** Exact approved CDNS logo, reduced losslessly for panel delivery. */
function panelBrand(): string
{
    $path=__DIR__.'/cdns-logo.webp';
    $bytes=@file_get_contents($path);
    if(!is_string($bytes)||strlen($bytes)>65536||hash('sha256',$bytes)!=='3a2c95666e5b81a51e226c4394db73e281c884114541695926d6bd5fd7dbecd6')
        return '<span class="panel-brand"><b>CDNS</b><span>VPS Control</span></span>';
    return '<span class="panel-brand"><img src="data:image/webp;base64,'.base64_encode($bytes).'" alt="CDNS" width="96" height="64"><span>VPS Control</span></span>';
}

function authAppearance(string $nonce): string
{
    return '<style nonce="'.html($nonce).'">'.<<<'CSS'
*{box-sizing:border-box}html{color-scheme:light dark}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#eef3f8;color:#142841;font:15px/1.6 system-ui,sans-serif}
main{width:min(100%,440px);background:white;padding:32px;border:1px solid #dbe5ee;border-radius:18px;box-shadow:0 12px 40px #10243b12}
.brand{margin-bottom:24px}.panel-brand{display:flex;align-items:center;gap:12px;font-weight:750;font-size:19px;color:#0c4381}.panel-brand img{object-fit:contain;flex:none;background:#08172c;border-radius:12px;padding:4px}.panel-brand span{letter-spacing:-.4px}@media(prefers-color-scheme:dark){.panel-brand{color:#9bd7ff}}
h1{font-size:25px;line-height:1.25;margin:0 0 12px;letter-spacing:-.5px}p{margin:12px 0}label{display:block;font-weight:600}input:not([type=hidden]){display:block;width:100%;max-width:100%;margin-top:5px;padding:11px 12px;border:1px solid #b6c6d5;border-radius:8px;background:#fff;color:#142841;font:inherit}button{width:100%;border:1px solid transparent;background:#125eae;color:white;border-radius:8px;padding:11px;font:600 15px system-ui;cursor:pointer}button:hover{background:#104984}button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid #0879cc;outline-offset:3px}
[role=alert]{background:#fff1ef;color:#a52b20;padding:10px;border-radius:7px}footer{border-top:1px solid #dbe5ee;margin-top:24px;padding-top:12px;color:#536880;font-size:12px}canvas{max-width:100%;height:auto;image-rendering:pixelated}code{overflow-wrap:anywhere}summary{cursor:pointer}details{margin:12px 0}a{color:#174a78}a:visited{color:#5b3d88}form+form{margin-top:14px}
@media(prefers-color-scheme:dark){body{background:#101b29;color:#e1eaf3}main{background:#192b3e;border-color:#33495e}input:not([type=hidden]){background:#112133;color:#e1eaf3;border-color:#526881}footer{color:#aabed0;border-color:#33495e}a{color:#9bd7ff}a:visited{color:#d2c1ff}a:focus-visible{outline-color:#63e2cd}[role=alert]{background:#482624;color:#ffd0c8}}
CSS
    .'</style>';
}

function panelReleaseLabel(): string
{
    $root=dirname(__DIR__,2);
    $version=trim((string)@file_get_contents($root.'/VERSION'));
    $build=trim((string)@file_get_contents($root.'/BUILD'));
    if (!preg_match('/\A[0-9]+\.[0-9]+\.[0-9]+(?:-[a-zA-Z0-9.-]+)?\z/D',$version)
        || !preg_match('/\A[0-9]{6}\z/D',$build)) return 'Versão não identificada';
    return 'Versão '.$version.' · Build '.$build;
}
