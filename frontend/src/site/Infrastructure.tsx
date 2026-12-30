// An illustrative network of requests around a shared stack of compute resources.
export function Infrastructure() {
  const links = [
    'M245 133 154 86H76',
    'M235 159 143 159 70 197H5',
    'M266 182 144 246H70',
    'M289 200 230 231V270L170 301',
    'M352 124 459 68H550',
    'M392 149H494L573 108H628',
    'M396 177H503L564 209H639',
    'M366 199 461 249H552',
    'M326 91V49L377 22H455',
    'M333 219V258L407 297H496',
  ]
  return (
    <svg className="illustration" viewBox="0 0 640 330" aria-hidden="true">
      <defs>
        <linearGradient id="top" x2=".8" y2="1">
          <stop stopColor="#82bfff" />
          <stop offset=".55" stopColor="#397cff" />
          <stop offset="1" stopColor="#1451eb" />
        </linearGradient>
        <linearGradient id="side">
          <stop stopColor="#427cff" />
          <stop offset=".49" stopColor="#1757ee" />
          <stop offset=".51" stopColor="#1046d2" />
          <stop offset="1" stopColor="#092f9c" />
        </linearGradient>
        <linearGradient id="ice">
          <stop stopColor="#e4f2ff" />
          <stop offset=".5" stopColor="#c0d9ff" />
          <stop offset="1" stopColor="#86adff" />
        </linearGradient>
        <filter id="glow" x="-50%" y="-60%" width="200%" height="230%">
          <feDropShadow dx="0" dy="14" stdDeviation="12" floodColor="#245ce3" floodOpacity=".24" />
        </filter>
        <g id="chip">
          <path d="M-117 0V23Q-117 30 -109 34L-10 85Q0 90 10 85L109 34Q117 30 117 23V0Z" fill="url(#side)" />
          <path
            d="M-110 -8 -12 -59Q0 -65 12 -59L110 -8Q124 0 110 8L12 59Q0 65 -12 59L-110 8Q-124 0 -110 -8Z"
            fill="url(#top)"
            stroke="#b3dfff"
            strokeWidth="2"
          />
          {[0, 1, 2].map((i) => (
            <circle key={i} cx={-93 + i * 10} cy={27 + i * 5} r="2.7" fill="#b5faff" />
          ))}
          <path d="m43 54 53 -27" stroke="#629fff" strokeWidth="3" strokeLinecap="round" />
        </g>
        <g id="cube">
          <path d="M-22 0V23L0 35 22 23V0Z" fill="url(#ice)" stroke="#779feb" />
          <path d="M-22 0 0 -12 22 0 0 12Z" fill="#f8fcff" stroke="#729ffe" />
          <path d="M0 12V35" stroke="#7ba5f6" />
        </g>
      </defs>
      {links.map((d, i) => (
        <path
          key={d}
          d={d}
          fill="none"
          stroke={i % 3 ? '#92b5ff' : '#477ff9'}
          strokeWidth="1.6"
          strokeDasharray={i % 3 ? '' : '5 5'}
        />
      ))}
      {[
        [76, 86],
        [143, 159],
        [144, 246],
        [230, 270],
        [459, 68],
        [573, 108],
        [503, 177],
        [461, 249],
        [377, 22],
        [407, 297],
      ].map(([x, y], i) => (
        <g key={x} transform={`translate(${x} ${y})`}>
          {i % 3 === 1 || i === 2 || i === 5 ? (
            <use href="#cube" y="-18" />
          ) : (
            <circle r="5" fill="#316bfa" stroke="white" strokeWidth="2" />
          )}
        </g>
      ))}
      <g filter="url(#glow)" transform="translate(315 108)">
        <use href="#chip" y="82" />
        <use href="#chip" y="41" />
        <use href="#chip" />
        <g
          transform="matrix(1 .51 -1 .51 1 0)"
          fill="none"
          stroke="white"
          strokeWidth="9"
          strokeLinecap="round"
        >
          <path d="M-38 24H-9L10 -24H38M0 7H23L40 24" />
          <circle cx="-38" cy="24" r="7" fill="white" />
          <circle cx="38" cy="-24" r="7" fill="#84ffef" stroke="#84ffef" />
        </g>
      </g>
    </svg>
  )
}
