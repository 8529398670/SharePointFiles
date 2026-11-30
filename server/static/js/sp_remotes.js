// The Remotes screen: the named drives anyone signed in can read, and, for an
// admin, adding and deleting them. Adding and deleting both go through Undo.
//
// Names, drive names and addresses come from SharePoint, so every one goes
// through textContent. See the note at the top of dom.js.
//
// app.js does not know this screen. The line at the foot of the file starts it
// just before the sidebar is built (Nav.init), which is when a screen has to
// have un-hidden its section.
const SpRemotes = {
  admin: false,

  async init( me ) {
    this.admin = me.role === "admin";
    Dom.show( Dom.get( "sp-remotes-panel" ) , true );
    if ( this.admin ) {
      Dom.show( Dom.get( "sp-remote-add-card" ) , true );
      Dom.show( Dom.get( "sp-remotes-actions-column" ) , true );
      Dom.onSubmit( Dom.get( "sp-remote-form" ) , this.onAdd.bind( this ) );
      Dom.get( "sp-remote-kind" ).addEventListener( "change" , () => this.syncKind() );
      this.syncKind();
    }
    // An account or a remote may have changed on another screen.
    window.addEventListener( "nav" , () => {
      if ( Nav.current() === "sp-remotes" ) this.refresh();
    } );
    await Promise.all( [ this.fillAccounts() , this.refresh() ] );
  },

  // Only the fields the chosen kind needs are shown.
  syncKind() {
    const kind = Dom.get( "sp-remote-kind" ).value;
    Dom.show( Dom.get( "sp-remote-drive-fields" ) , kind === "drive" );
    Dom.show( Dom.get( "sp-remote-site-fields" ) , kind === "site" );
  },

  // Only an https address is made a link: the text came from elsewhere.
  safeUrl( value ) {
    return typeof value === "string" && value.startsWith( "https://" ) ? value : "";
  },

  async fillAccounts() {
    if ( !this.admin ) return;
    try {
      const accounts = await Api.request( "/api/sp/accounts?limit=1000" );
      const select = Dom.get( "sp-remote-account" );
      const chosen = select.value;
      Dom.swap( select , Dom.el( "option" , { text: I18n.get( "sharepoint.account_default" ) , attrs: { value: "" } } ) ,
        ...accounts.accounts.map( ( account ) => Dom.el( "option" , { text: account.name , attrs: { value: account.name } } ) ) );
      if ( Array.from( select.options ).some( ( option ) => option.value === chosen ) ) select.value = chosen;
    } catch ( error ) {
      App.showError( error.message );
    }
  },

  // What the form asks for, with only the fields its kind uses.
  body() {
    const value = ( id ) => Dom.get( id ).value.trim();
    const kind = Dom.get( "sp-remote-kind" ).value;
    const body = { name: value( "sp-remote-name" ) , kind: kind , account: Dom.get( "sp-remote-account" ).value };
    if ( kind === "drive" ) body.drive_id = value( "sp-remote-drive-id" );
    if ( kind === "site" ) {
      body.host = value( "sp-remote-host" );
      body.site = value( "sp-remote-site" );
      body.library = value( "sp-remote-library" );
    }
    return body;
  },

  path( name , verb ) {
    return "/api/admin/sp/remotes/" + encodeURIComponent( name ) + "/" + verb;
  },

  async onAdd( event ) {
    event.preventDefault();
    const body = this.body();
    let reply;
    try {
      reply = await Api.post( "/api/admin/sp/remotes" , body );
    } catch ( error ) {
      // When a site has several libraries, the text lists them.
      App.showError( error.message );
      return;
    }
    [ "sp-remote-name" , "sp-remote-drive-id" , "sp-remote-host" , "sp-remote-site" , "sp-remote-library" ].forEach( ( id ) => { Dom.get( id ).value = ""; } );
    await this.refresh();
    const key = reply.created ? "sharepoint.remote_added" : "sharepoint.remote_replaced";
    Dom.toast( I18n.get( key ).replace( "{name}" , () => reply.remote.name ) , "ok" );
    // Replacing one cannot be undone by deleting it: the old one would be lost.
    if ( reply.created ) {
      Undo.record( {
        label: I18n.get( "sharepoint.undo_added_remote" ),
        undo: async () => { await Api.post( this.path( reply.remote.name , "delete" ) ); await this.refresh(); },
        redo: async () => { await Api.post( "/api/admin/sp/remotes" , body ); await this.refresh(); },
      } );
    }
    Undo.saved( Dom.get( "sp-remote-form" ) );
  },

  // Delete asks nothing and offers Undo: the drive itself is not touched.
  deleteButton( remote ) {
    return Dom.el( "button" , {
      class: "btn btn-sm btn-outline-danger",
      text: I18n.get( "sharepoint.delete_button" ),
      attrs: { type: "button" },
      on: { click: async () => {
        try {
          await Undo.run( {
            label: I18n.get( "sharepoint.undo_deleted_remote" ),
            toast: true,
            do: async () => { await Api.post( this.path( remote.name , "delete" ) ); await this.refresh(); },
            undo: async () => { await Api.post( this.path( remote.name , "restore" ) ); await this.refresh(); },
          } );
        } catch ( error ) { App.showError( error.message ); }
      } },
    } );
  },

  linkCell( remote ) {
    const link = this.safeUrl( remote.web_url );
    if ( link === "" ) return Dom.el( "td" );
    const label = I18n.get( "sharepoint.open_link" ).replace( "{name}" , () => remote.name );
    return Dom.el( "td" , { children: [ Dom.el( "a" , {
      attrs: { href: link , target: "_blank" , rel: "noopener noreferrer" , "aria-label": label , title: label , "data-no-track": "" },
      children: [ Dom.el( "i" , { class: "bi bi-box-arrow-up-right" , attrs: { "aria-hidden": "true" } } ) ],
    } ) ] } );
  },

  async refresh() {
    const body = Dom.get( "sp-remotes-table" ).querySelector( "tbody" );
    await Pager.load( "sp-remotes-table" , "remotes" ,
      ( offset ) => Api.request( "/api/sp/remotes" + ( offset ? "?offset=" + offset : "" ) ) ,
      ( remote ) => {
        const cells = [
          Dom.el( "td" , { class: "text-break" , text: remote.name } ),
          Dom.el( "td" , { text: remote.account } ),
          Dom.el( "td" , { text: remote.drive_type } ),
          Dom.el( "td" , { class: "text-break" , text: remote.drive_name } ),
          this.linkCell( remote ),
        ];
        if ( this.admin ) cells.push( Dom.el( "td" , { children: [ Dom.rowActions( remote.name , [ this.deleteButton( remote ) ] ) ] } ) );
        body.appendChild( Dom.el( "tr" , { children: cells } ) );
      } );
  },
};
