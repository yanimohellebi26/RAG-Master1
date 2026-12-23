/** Vidéos YouTube proposées par l'API Flask (absentes de la démo). */

import React from 'react'
import IndexVideoButton from '../ui/IndexVideoButton'

export default function ChatVideos({ results }) {
  const { concept, videos, queries = [] } = results
  return (
    <section className="videos">
      <h3>Vidéos sur {concept}</h3>
      <ul>
        {videos.map(video => (
          <li key={video.url}>
            <a href={video.url} target="_blank" rel="noopener noreferrer">
              {video.thumbnail && <img src={video.thumbnail} alt="" loading="lazy" />}
              <span>
                {video.title}
                <small>{[video.channel, video.duration].filter(Boolean).join(', ')}</small>
              </span>
            </a>
            <IndexVideoButton videoUrl={video.url} />
          </li>
        ))}
      </ul>
      {queries.length > 0 && (
        <p>
          Chercher sur YouTube :{' '}
          {queries.map((q, i) => {
            const query = typeof q === 'string' ? q : q.query
            return (
              <React.Fragment key={query}>
                {i > 0 && ', '}
                <a
                  href={`https://www.youtube.com/results?search_query=${encodeURIComponent(query)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {query}
                </a>
              </React.Fragment>
            )
          })}
        </p>
      )}
    </section>
  )
}
